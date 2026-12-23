"""Validate shared community profiles without transforming supplied data.

Validation checks hierarchy structure, rank ordering, observation identity,
numeric bounds, and metadata. It never normalizes abundances, derives
residual mass, or turns absent observations into zero.

Cumulative abundance reconciliation belongs to the derived-view layer.
"""

import math
import re
from collections.abc import Iterable

from workflow_coda.text import has_visible_text

from .model import (
    AbundanceObservation,
    IdentifiedProfile,
    TaxonomyCollection,
    TaxonomyNode,
    TaxonomyProfile,
)

_RANK_KEY = re.compile(r"[a-z][a-z0-9_]*")


class CommunityValidationError(ValueError):
    """A community profile violates the shared data contract."""


def _fail(message: str) -> CommunityValidationError:
    return CommunityValidationError(f"Community profile: {message}")


def _text(value: object, subject: str) -> None:
    if not isinstance(value, str) or not has_visible_text(value):
        raise _fail(f"{subject} must contain visible text, got {value!r}")


def _optional_text(value: object, subject: str) -> None:
    if value is not None:
        _text(value, subject)


def _choice(value: object, choices: tuple[str, ...], subject: str) -> None:
    if not isinstance(value, str) or value not in choices:
        raise _fail(f"{subject} must be one of {choices!r}, got {value!r}")


def _tolerance(value: float) -> None:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value < 0
    ):
        raise _fail("bound tolerance must be a finite, non-negative number")


def _ranks(profile: TaxonomyProfile) -> dict[str, int]:
    positions: dict[str, int] = {}
    for index, rank in enumerate(profile.ranks):
        if not isinstance(rank.key, str) or _RANK_KEY.fullmatch(rank.key) is None:
            raise _fail(f"rank key must be lowercase snake_case, got {rank.key!r}")
        _text(rank.label, f"rank {rank.key!r} label")
        if rank.key in positions:
            raise _fail(f"duplicate rank key {rank.key!r}")
        positions[rank.key] = index
    return positions


def _record_fields(node: TaxonomyNode) -> None:
    if any(
        value is not None
        for value in (
            node.rank,
            node.taxon_id,
            node.taxonomy_namespace,
            node.feature_id,
        )
    ):
        raise _fail(
            f"record node {node.node_id!r} must not carry rank or external identity"
        )


def _node_fields(node: TaxonomyNode, ranks: dict[str, int]) -> None:
    _text(node.node_id, "node_id")
    _text(node.label, f"node {node.node_id!r} label")
    _choice(
        node.kind,
        ("root", "taxon", "feature", "unknown", "record"),
        f"node {node.node_id!r} kind",
    )

    for field, value in (
        ("parent_id", node.parent_id),
        ("taxon_id", node.taxon_id),
        ("taxonomy_namespace", node.taxonomy_namespace),
        ("feature_id", node.feature_id),
    ):
        _optional_text(value, f"node {node.node_id!r} {field}")

    if node.rank is not None and node.rank not in ranks:
        raise _fail(f"node {node.node_id!r} names undeclared rank {node.rank!r}")
    if node.taxonomy_namespace is not None and node.taxon_id is None:
        raise _fail(
            f"node {node.node_id!r} has a taxonomy namespace without a taxon_id"
        )
    if node.kind == "root":
        _root_fields(node)
    elif node.kind == "feature":
        _feature_fields(node)
    elif node.kind == "record":
        _record_fields(node)
    elif node.feature_id is not None:
        raise _fail(f"node {node.node_id!r}: feature_id requires kind 'feature'")


def _root_fields(node: TaxonomyNode) -> None:
    if node.parent_id is not None:
        raise _fail(f"root node {node.node_id!r} must not have a parent")
    if any(
        value is not None
        for value in (
            node.rank,
            node.taxon_id,
            node.taxonomy_namespace,
            node.feature_id,
        )
    ):
        raise _fail(
            f"root node {node.node_id!r} must not carry rank or external identity"
        )


def _feature_fields(node: TaxonomyNode) -> None:
    if node.feature_id is None:
        raise _fail(f"feature node {node.node_id!r} requires feature_id")
    if node.rank is not None:
        raise _fail(f"feature node {node.node_id!r} must not carry a taxonomic rank")
    if node.taxon_id is not None or node.taxonomy_namespace is not None:
        raise _fail(f"feature node {node.node_id!r} must not carry taxonomic identity")


def _nodes(
    profile: TaxonomyProfile,
    ranks: dict[str, int],
) -> dict[str, TaxonomyNode]:
    nodes: dict[str, TaxonomyNode] = {}
    for node in profile.nodes:
        _node_fields(node, ranks)
        if node.node_id in nodes:
            raise _fail(f"duplicate node_id {node.node_id!r}")
        nodes[node.node_id] = node

    if not nodes:
        raise _fail("the hierarchy requires a root node, including empty profiles")

    roots = [node for node in nodes.values() if node.kind == "root"]
    if len(roots) != 1:
        raise _fail(f"the hierarchy requires exactly one root, got {len(roots)}")

    _parents(nodes)
    return nodes


def _parents(nodes: dict[str, TaxonomyNode]) -> None:
    for node in nodes.values():
        if node.kind == "root":
            continue
        if node.parent_id is None:
            raise _fail(f"non-root node {node.node_id!r} requires a parent")
        if node.parent_id not in nodes:
            raise _fail(f"node {node.node_id!r} has unknown parent {node.parent_id!r}")
        if nodes[node.parent_id].kind in ("feature", "record"):
            raise _fail(
                f"node {node.node_id!r} has a terminal record or feature "
                "node as its parent"
            )


def _hierarchy_order(
    nodes: dict[str, TaxonomyNode],
) -> tuple[str, ...]:
    """Return parent-before-child order while detecting cycles iteratively."""
    finished: set[str] = set()
    ordered: list[str] = []

    for start in nodes:
        path: list[str] = []
        visiting: set[str] = set()
        current: str | None = start

        while current is not None and current not in finished:
            if current in visiting:
                raise _fail(f"hierarchy contains a cycle at node {current!r}")
            visiting.add(current)
            path.append(current)
            current = nodes[current].parent_id

        for node_id in reversed(path):
            finished.add(node_id)
            ordered.append(node_id)

    return tuple(ordered)


def _rank_order(
    nodes: dict[str, TaxonomyNode],
    order: tuple[str, ...],
    ranks: dict[str, int],
) -> None:
    """Check ranked ancestors even when unranked nodes intervene."""
    nearest_rank: dict[str, int | None] = {}

    for node_id in order:
        node = nodes[node_id]
        inherited = nearest_rank[node.parent_id] if node.parent_id is not None else None
        position = ranks[node.rank] if node.rank is not None else None
        if position is not None and inherited is not None:
            if position <= inherited:
                raise _fail(
                    f"node {node_id!r}: rank {node.rank!r} does not follow "
                    "its nearest ranked ancestor"
                )
        nearest_rank[node_id] = position if position is not None else inherited


def _finite_number(value: object, subject: str) -> None:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
    ):
        raise _fail(f"{subject} must be a finite number, got {value!r}")
    if value < 0:
        raise _fail(f"{subject} must be non-negative, got {value!r}")


def _observation_fields(
    observation: AbundanceObservation,
    maximum: float | None,
    tolerance: float,
) -> None:
    subject = f"node {observation.node_id!r} {observation.kind!r} observation"
    _choice(observation.kind, ("direct", "clade"), f"{subject} kind")

    if observation.value is not None:
        _finite_number(observation.value, f"{subject} value")
        if maximum is not None and observation.value > maximum + tolerance:
            raise _fail(
                f"{subject} value exceeds {maximum} (bound tolerance {tolerance})"
            )

    count = observation.reported_count
    if count is not None and (
        isinstance(count, bool) or not isinstance(count, int) or count < 0
    ):
        raise _fail(f"{subject} reported_count must be a non-negative integer")

    if observation.source_text is not None and not isinstance(
        observation.source_text, str
    ):
        raise _fail(f"{subject} source_text must be a string or None")

    _location(observation)


def _location(observation: AbundanceObservation) -> None:
    location = observation.location
    if location is None:
        return

    line = location.line
    if line is not None and (
        isinstance(line, bool) or not isinstance(line, int) or line < 1
    ):
        raise _fail("source line must be a positive integer")
    _optional_text(location.record_id, "source record_id")


def _observations(
    profile: TaxonomyProfile,
    nodes: dict[str, TaxonomyNode],
    tolerance: float,
) -> None:
    maximum = {"fraction": 1.0, "percent": 100.0, "count": None}[profile.units]
    seen: set[tuple[str, str]] = set()

    for observation in profile.observations:
        if observation.node_id not in nodes:
            raise _fail(f"observation names unknown node {observation.node_id!r}")
        _observation_fields(observation, maximum, tolerance)
        key = (observation.node_id, observation.kind)
        if key in seen:
            raise _fail(
                f"duplicate {observation.kind!r} observation for "
                f"node {observation.node_id!r}"
            )
        seen.add(key)


def _metadata(items: Iterable[tuple[str, str]]) -> None:
    """Metadata may repeat keys; native formats can supply repeated facts."""
    for key, value in items:
        _text(key, "provenance metadata key")
        if not isinstance(value, str):
            raise _fail("provenance metadata values must be strings")


def _profile_fields(profile: TaxonomyProfile) -> None:
    _choice(profile.units, ("fraction", "percent", "count"), "units")
    _choice(
        profile.denominator,
        (
            "all_reads",
            "classified_reads",
            "profiled_organisms",
            "supplied_features",
            "unknown",
        ),
        "denominator",
    )
    _choice(
        profile.completeness,
        ("complete", "subset", "unknown"),
        "completeness",
    )

    provenance = profile.provenance
    _text(provenance.format, "provenance format")
    for field, value in (
        ("tool", provenance.tool),
        ("tool_version", provenance.tool_version),
        ("database", provenance.database),
        ("database_version", provenance.database_version),
    ):
        _optional_text(value, f"provenance {field}")
    _metadata(provenance.metadata)


def validate_profile(
    profile: TaxonomyProfile,
    *,
    bound_tolerance: float = 0.0,
) -> None:
    """Validate a profile in its supplied units, without modifying it.

    bound_tolerance is an absolute tolerance in those units, supplied by
    the format adapter. It permits rounded fraction/percentage bounds;
    it does not permit negative values or change any reported value.

    An empty profile contains a root node and no abundance observations.
    Completeness does not require a particular total at this boundary.
    """
    _tolerance(bound_tolerance)
    _profile_fields(profile)
    ranks = _ranks(profile)
    nodes = _nodes(profile, ranks)
    order = _hierarchy_order(nodes)
    _rank_order(nodes, order, ranks)
    _observations(profile, nodes, bound_tolerance)


def _identified_profile(item: IdentifiedProfile) -> None:
    _text(item.profile_id, "collection profile_id")
    _optional_text(item.label, f"profile {item.profile_id!r} label")


def validate_collection(
    collection: TaxonomyCollection,
    *,
    bound_tolerance: float = 0.0,
) -> None:
    """Validate profile identities and members, allowing an empty collection.

    Cross-profile analytical compatibility is a separate operation.
    Collection adapters with different per-profile rounding policies
    should validate their members individually.
    """
    _tolerance(bound_tolerance)
    identifiers: set[str] = set()

    for item in collection.profiles:
        _identified_profile(item)
        if item.profile_id in identifiers:
            raise _fail(f"duplicate collection profile_id {item.profile_id!r}")
        identifiers.add(item.profile_id)

        try:
            validate_profile(
                item.profile,
                bound_tolerance=bound_tolerance,
            )
        except CommunityValidationError as exc:
            raise CommunityValidationError(
                f"Collection profile {item.profile_id!r}: {exc}"
            ) from exc
