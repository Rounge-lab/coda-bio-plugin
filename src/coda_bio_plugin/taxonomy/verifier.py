"""Verification of plugin-owned single-profile taxonomy TSV formats.

Parsers validate format grammar and shared profile structure. Hierarchy
reconciliation checks abundance constraints without normalization.

Criteria add pipeline completeness promises, not biological quality
thresholds or visualization settings.
"""

import difflib
import re
from collections.abc import Callable, Mapping
from typing import Final

from workflow_coda.artifact_store import JsonValue
from workflow_coda.errors import VerificationError
from workflow_coda.plugins import ArtifactVerifier

from ..community.hierarchy import ReconciliationPolicy, build_hierarchy
from ..community.model import TaxonomyProfile
from ..community.validation import CommunityValidationError
from .abundance_parser import (
    FORMAT as ABUNDANCE_FORMAT,
)
from .abundance_parser import (
    TaxonomyAbundanceParseError,
    parse_taxonomy_abundance,
)
from .nodes_parser import (
    FORMAT as NODES_FORMAT,
)
from .nodes_parser import (
    TaxonomyNodesParseError,
    parse_taxonomy_nodes,
)

_CRITERIA: Final[tuple[str, ...]] = ("min_rows", "required_ranks")
_INTEGER: Final[re.Pattern[str]] = re.compile(r"[0-9]+")

type ProfileParser = Callable[[str], TaxonomyProfile]


def _check_keys(
    criteria: Mapping[str, JsonValue],
    format_name: str,
) -> None:
    findings: list[str] = []

    for key in sorted(criteria):
        if key in _CRITERIA:
            continue
        close = difflib.get_close_matches(key, _CRITERIA, n=1)
        hint = f" (did you mean {close[0]!r}?)" if close else ""
        findings.append(f"unknown criterion {key!r}{hint}")

    if findings:
        raise VerificationError(
            f"{format_name} verification: "
            + ", ".join(findings)
            + " — accepted criteria: "
            + ", ".join(repr(key) for key in _CRITERIA)
        )


def _min_rows(
    criteria: Mapping[str, JsonValue],
    format_name: str,
) -> int:
    value = criteria.get("min_rows", 0)

    if isinstance(value, str) and _INTEGER.fullmatch(value):
        try:
            value = int(value)
        except ValueError as exc:
            raise VerificationError(
                f"{format_name} verification: 'min_rows' is too large"
            ) from exc

    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise VerificationError(
            f"{format_name} verification: 'min_rows' must be "
            f"a non-negative integer, got {value!r}"
        )

    return value


def _required_ranks(
    criteria: Mapping[str, JsonValue],
    format_name: str,
) -> list[str]:
    value = criteria.get("required_ranks", [])

    if isinstance(value, str):
        names = [] if not value.strip() else [part.strip() for part in value.split(",")]
    elif isinstance(value, list):
        names = []
        for item in value:
            if not isinstance(item, str):
                raise VerificationError(
                    f"{format_name} verification: 'required_ranks' must "
                    "be a list of rank keys or a comma-separated string, "
                    f"got {value!r}"
                )
            names.append(item.strip())
    else:
        raise VerificationError(
            f"{format_name} verification: 'required_ranks' must "
            "be a list of rank keys or a comma-separated string, "
            f"got {value!r}"
        )

    seen: set[str] = set()
    for name in names:
        if not name:
            raise VerificationError(
                f"{format_name} verification: 'required_ranks' contains an empty name"
            )
        if name in seen:
            raise VerificationError(
                f"{format_name} verification: 'required_ranks' names {name!r} twice"
            )
        seen.add(name)

    return names


def _decode(data: bytes, format_name: str) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise VerificationError(
            f"{format_name} verification: invalid UTF-8: {exc}"
        ) from exc


def _verify(
    data: bytes,
    criteria: Mapping[str, JsonValue],
    *,
    format_name: str,
    parser: ProfileParser,
    policy: ReconciliationPolicy,
) -> dict[str, JsonValue]:
    _check_keys(criteria, format_name)
    minimum = _min_rows(criteria, format_name)
    required = _required_ranks(criteria, format_name)
    text = _decode(data, format_name)

    try:
        profile = parser(text)
        hierarchy = build_hierarchy(profile, policy=policy)
    except (
        TaxonomyAbundanceParseError,
        TaxonomyNodesParseError,
        CommunityValidationError,
    ) as exc:
        raise VerificationError(f"{format_name} verification: {exc}") from exc

    row_count = len(profile.observations)
    if row_count < minimum:
        raise VerificationError(
            f"{format_name} verification: requires at least "
            f"{minimum} abundance observation rows, got {row_count}"
        )

    declared = {rank.key for rank in profile.ranks}
    missing = [rank for rank in required if rank not in declared]
    if missing:
        raise VerificationError(
            f"{format_name} verification: required ranks not declared: "
            + ", ".join(repr(rank) for rank in missing)
        )

    available_ranks: list[JsonValue] = []
    available_ranks.extend(rank.key for rank in profile.ranks)

    checked_ranks: list[JsonValue] = []
    checked_ranks.extend(required)

    notes: list[JsonValue] = []
    notes.extend(hierarchy.notes)

    root_id = next(node.node_id for node in profile.nodes if node.kind == "root")
    root = next(
        abundance for abundance in hierarchy.nodes if abundance.node_id == root_id
    )

    return {
        "format": format_name,
        "status": "ok",
        "schema_version": "1.0",
        "profile_count": 1,
        "row_count": row_count,
        "node_count": len(profile.nodes),
        "available_ranks": available_ranks,
        "units": profile.units,
        "denominator": profile.denominator,
        "completeness": profile.completeness,
        "root_total": root.total,
        "missing_observation_count": sum(
            observation.value is None for observation in profile.observations
        ),
        "unresolved_direct_node_count": sum(
            abundance.direct is None for abundance in hierarchy.nodes
        ),
        "min_rows_checked": minimum,
        "required_ranks_checked": checked_ranks,
        "reconciliation_notes": notes,
    }


def verify_taxonomy_abundance(
    data: bytes,
    criteria: Mapping[str, JsonValue],
) -> dict[str, JsonValue]:
    """Verify compact non-overlapping lineage abundance records."""
    return _verify(
        data,
        criteria,
        format_name=ABUNDANCE_FORMAT,
        parser=parse_taxonomy_abundance,
        policy=ReconciliationPolicy(
            absent_direct_is_zero=True,
            tolerance=0.0,
        ),
    )


def verify_taxonomy_nodes(
    data: bytes,
    criteria: Mapping[str, JsonValue],
) -> dict[str, JsonValue]:
    """Verify explicit taxonomy nodes and abundance constraints."""
    return _verify(
        data,
        criteria,
        format_name=NODES_FORMAT,
        parser=parse_taxonomy_nodes,
        policy=ReconciliationPolicy(
            absent_direct_is_zero=False,
            tolerance=0.0,
        ),
    )


TAXONOMY_VERIFIERS: Final[tuple[ArtifactVerifier, ...]] = (
    ArtifactVerifier(
        format=ABUNDANCE_FORMAT,
        verify=verify_taxonomy_abundance,
    ),
    ArtifactVerifier(
        format=NODES_FORMAT,
        verify=verify_taxonomy_nodes,
    ),
)
