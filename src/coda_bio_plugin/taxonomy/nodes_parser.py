"""Parse the explicit single-profile taxonomy node TSV.

Repeated node definitions must agree. Direct and clade observations
remain separate source constraints rather than additive records.
"""

import csv
import io
import math
from typing import cast

from ..community.model import (
    AbundanceDenominator,
    AbundanceObservation,
    AbundanceUnit,
    NodeKind,
    ObservationKind,
    ProfileCompleteness,
    ProfileProvenance,
    SourceLocation,
    TaxonomyNode,
    TaxonomyProfile,
    TaxonomyRank,
)
from ..community.validation import validate_profile
from .tsv import TsvReader, parse_metadata

FORMAT = "bio.taxonomy_nodes"

_REQUIRED_COLUMNS = frozenset(
    {
        "node_id",
        "parent_id",
        "node_kind",
        "rank",
        "name",
        "abundance",
        "value_kind",
    }
)

_OPTIONAL_COLUMNS = frozenset(
    {
        "taxon_id",
        "taxonomy_namespace",
        "feature_id",
        "reported_count",
    }
)


class TaxonomyNodesParseError(ValueError):
    """The explicit taxonomy node input is malformed."""


def _error(message: str) -> TaxonomyNodesParseError:
    return TaxonomyNodesParseError(f"{FORMAT}: {message}")


def _choice(
    raw: str,
    choices: tuple[str, ...],
    subject: str,
) -> str:
    if raw not in choices:
        raise _error(f"{subject} must be one of {choices!r}, got {raw!r}")
    return raw


def _ranks(metadata: dict[str, str]) -> tuple[TaxonomyRank, ...]:
    keys = tuple(part.strip() for part in metadata["ranks"].split(","))
    if any(not key for key in keys):
        raise _error("ranks must contain nonempty comma-separated keys")
    if len(set(keys)) != len(keys):
        raise _error("ranks contains duplicate keys")

    return tuple(
        TaxonomyRank(key=key, label=key.replace("_", " ").capitalize()) for key in keys
    )


def _header(reader: TsvReader, offset: int) -> list[str]:
    try:
        header = next(reader)
    except StopIteration as exc:
        raise _error("missing TSV header") from exc

    if len(header) != len(set(header)):
        raise _error(f"line {offset + 1}: duplicate header columns")

    missing = sorted(_REQUIRED_COLUMNS - set(header))
    extra = sorted(set(header) - (_REQUIRED_COLUMNS | _OPTIONAL_COLUMNS))
    if missing or extra:
        raise _error(
            f"invalid header; missing columns: {missing!r}; unknown columns: {extra!r}"
        )
    return header


def _optional(row: dict[str, str], key: str) -> str | None:
    return row.get(key, "").strip() or None


def _node(row: dict[str, str], line: int) -> TaxonomyNode:
    kind = cast(
        NodeKind,
        _choice(
            row["node_kind"].strip(),
            ("root", "taxon", "feature", "record", "unknown"),
            f"line {line}: node_kind",
        ),
    )
    return TaxonomyNode(
        node_id=row["node_id"].strip(),
        parent_id=_optional(row, "parent_id"),
        label=row["name"].strip(),
        kind=kind,
        rank=_optional(row, "rank"),
        taxon_id=_optional(row, "taxon_id"),
        taxonomy_namespace=_optional(row, "taxonomy_namespace"),
        feature_id=_optional(row, "feature_id"),
    )


def _value(raw: str, line: int) -> float | None:
    if not raw.strip():
        return None
    try:
        value = float(raw)
    except ValueError as exc:
        raise _error(f"line {line}: invalid abundance {raw!r}") from exc

    if not math.isfinite(value) or value < 0:
        raise _error(f"line {line}: abundance must be finite and non-negative")
    return value


def _count(raw: str, line: int) -> int | None:
    value = raw.strip()
    if not value:
        return None
    if not value.isascii() or not value.isdecimal():
        raise _error(f"line {line}: reported_count must be a non-negative integer")
    try:
        return int(value)
    except ValueError as exc:
        raise _error(f"line {line}: reported_count is too large") from exc


def _observation(
    row: dict[str, str],
    node_id: str,
    line: int,
) -> AbundanceObservation | None:
    raw_kind = row["value_kind"].strip()
    raw_value = row["abundance"]
    raw_count = row.get("reported_count", "")

    if not raw_kind:
        if raw_value.strip() or raw_count.strip():
            raise _error(
                f"line {line}: abundance and reported_count require value_kind"
            )
        return None

    kind = cast(
        ObservationKind,
        _choice(
            raw_kind,
            ("direct", "clade"),
            f"line {line}: value_kind",
        ),
    )
    return AbundanceObservation(
        node_id=node_id,
        kind=kind,
        value=_value(raw_value, line),
        source_text=raw_value,
        reported_count=_count(raw_count, line),
        location=SourceLocation(line=line, record_id=node_id),
    )


def _rows(
    reader: TsvReader,
    header: list[str],
    offset: int,
) -> tuple[tuple[TaxonomyNode, ...], tuple[AbundanceObservation, ...]]:
    nodes: dict[str, TaxonomyNode] = {}
    observations: list[AbundanceObservation] = []
    seen: set[tuple[str, str]] = set()

    for fields in reader:
        line = offset + reader.line_num
        if len(fields) != len(header):
            raise _error(
                f"line {line}: expected {len(header)} fields, got {len(fields)}"
            )

        row = dict(zip(header, fields, strict=True))
        node = _node(row, line)
        previous = nodes.get(node.node_id)

        if previous is not None and previous != node:
            raise _error(
                f"line {line}: conflicting definition for node {node.node_id!r}"
            )
        nodes[node.node_id] = node

        observation = _observation(row, node.node_id, line)
        if observation is None:
            continue

        key = (node.node_id, observation.kind)
        if key in seen:
            raise _error(
                f"line {line}: duplicate {observation.kind!r} observation "
                f"for node {node.node_id!r}"
            )
        seen.add(key)
        observations.append(observation)

    if not nodes:
        nodes["root"] = TaxonomyNode(
            node_id="root",
            parent_id=None,
            label="All supplied records",
            kind="root",
        )

    return tuple(nodes.values()), tuple(observations)


def parse_taxonomy_nodes(text: str) -> TaxonomyProfile:
    """Parse an explicit single-profile node TSV.

    Structural-only rows carry no observation. Explicitly missing
    observations retain their direct/clade kind and unavailable value.

    Parent nodes may occur after their children. Repeated definitions
    are permitted only when all node fields agree.
    """
    metadata, body, offset = parse_metadata(text, error=_error)
    ranks = _ranks(metadata)

    units = cast(
        AbundanceUnit,
        _choice(
            metadata["units"],
            ("fraction", "percent", "count"),
            "units",
        ),
    )
    denominator = cast(
        AbundanceDenominator,
        _choice(
            metadata["denominator"],
            (
                "all_reads",
                "classified_reads",
                "profiled_organisms",
                "supplied_features",
                "unknown",
            ),
            "denominator",
        ),
    )
    completeness = cast(
        ProfileCompleteness,
        _choice(
            metadata["completeness"],
            ("complete", "subset", "unknown"),
            "completeness",
        ),
    )

    reader = csv.reader(
        io.StringIO(body, newline=""),
        delimiter="\t",
        strict=True,
    )
    try:
        header = _header(reader, offset)
        nodes, observations = _rows(reader, header, offset)
    except csv.Error as exc:
        raise _error(f"line {offset + reader.line_num}: malformed TSV: {exc}") from exc

    profile = TaxonomyProfile(
        ranks=ranks,
        nodes=nodes,
        observations=observations,
        units=units,
        denominator=denominator,
        completeness=completeness,
        provenance=ProfileProvenance(
            format=FORMAT,
            metadata=tuple(metadata.items()),
        ),
    )
    validate_profile(profile)
    return profile
