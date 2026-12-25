"""Aggregate non-overlapping hierarchy mass at a declared taxonomy rank.

Rank aggregation preserves supplied units and missingness. It does not
normalize abundances, select top taxa, or combine categories into Other.

Category identities are local to the profile. Cross-profile alignment
must use compatible external identities or full lineage identities.
"""

import math
from dataclasses import dataclass
from typing import Literal

from .hierarchy import HierarchyAbundance, NodeAbundance
from .model import TaxonomyNode
from .validation import CommunityValidationError

type RankCategoryKind = Literal["assigned", "unresolved", "unknown"]


@dataclass(frozen=True, slots=True, kw_only=True)
class RankCategory:
    """One abundance category at a requested rank.

    assigned categories represent supplied taxonomic assignments.
    unresolved categories are anchored to a known ranked ancestor.
    unknown categories have no known ranked ancestor.

    value is None when any contributing direct mass is unavailable.
    known_value preserves the established portion without presenting it
    as a complete category abundance.

    lineage contains local taxonomy node IDs, excluding root and feature
    nodes. An unresolved lineage ends at its known anchor.
    """

    kind: RankCategoryKind
    anchor_id: str
    label: str
    lineage: tuple[str, ...]
    value: float | None
    known_value: float
    contributing_nodes: tuple[str, ...]
    missing_nodes: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class RankAbundance:
    """Non-overlapping categories in the hierarchy's original units."""

    hierarchy: HierarchyAbundance
    rank: str
    categories: tuple[RankCategory, ...]
    total: float | None
    known_total: float
    notes: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class _CategoryIdentity:
    kind: RankCategoryKind
    anchor_id: str
    label: str
    lineage: tuple[str, ...]


@dataclass(slots=True, kw_only=True)
class _Contributions:
    identity: _CategoryIdentity
    values: list[float]
    nodes: list[str]
    missing: list[str]


def _sum(values: list[float], subject: str) -> float:
    try:
        result = math.fsum(values)
    except OverflowError as exc:
        raise CommunityValidationError(
            f"Community profile: {subject} abundance sum overflows"
        ) from exc
    if not math.isfinite(result):
        raise CommunityValidationError(
            f"Community profile: {subject} abundance sum is not finite"
        )
    return result


def _lineage(
    node_id: str,
    nodes: dict[str, TaxonomyNode],
) -> tuple[str, ...]:
    result: list[str] = []
    current: str | None = node_id

    while current is not None:
        node = nodes[current]
        if node.kind not in ("root", "feature", "record"):
            result.append(current)
        current = node.parent_id

    return tuple(reversed(result))


def _identity(
    node_id: str,
    nodes: dict[str, TaxonomyNode],
    positions: dict[str, int],
    rank: str,
    rank_label: str,
    root_id: str,
) -> _CategoryIdentity:
    target_position = positions[rank]
    current: str | None = node_id
    unresolved_anchor: TaxonomyNode | None = None

    while current is not None:
        node = nodes[current]

        # Explicitly unknown nodes do not establish taxonomic assignment,
        # even if their source format associates them with a named rank.
        if node.kind == "taxon" and node.rank is not None:
            position = positions[node.rank]
            if position == target_position:
                return _CategoryIdentity(
                    kind="assigned",
                    anchor_id=node.node_id,
                    label=node.label,
                    lineage=_lineage(node.node_id, nodes),
                )
            if position < target_position and unresolved_anchor is None:
                unresolved_anchor = node

        current = node.parent_id

    if unresolved_anchor is not None:
        return _CategoryIdentity(
            kind="unresolved",
            anchor_id=unresolved_anchor.node_id,
            label=(f"Unresolved {rank_label} within {unresolved_anchor.label}"),
            lineage=_lineage(unresolved_anchor.node_id, nodes),
        )

    return _CategoryIdentity(
        kind="unknown",
        anchor_id=root_id,
        label=f"No assigned taxonomy at {rank_label}",
        lineage=(),
    )


def _add(
    contributions: dict[tuple[str, str], _Contributions],
    identity: _CategoryIdentity,
    abundance: NodeAbundance,
) -> None:
    key = (identity.kind, identity.anchor_id)
    group = contributions.get(key)

    if group is None:
        group = _Contributions(
            identity=identity,
            values=[],
            nodes=[],
            missing=[],
        )
        contributions[key] = group

    group.nodes.append(abundance.node_id)
    if abundance.direct is None:
        group.missing.append(abundance.node_id)
    else:
        group.values.append(abundance.direct)


def _category(group: _Contributions) -> RankCategory:
    known_value = _sum(group.values, group.identity.label)
    return RankCategory(
        kind=group.identity.kind,
        anchor_id=group.identity.anchor_id,
        label=group.identity.label,
        lineage=group.identity.lineage,
        value=None if group.missing else known_value,
        known_value=known_value,
        contributing_nodes=tuple(group.nodes),
        missing_nodes=tuple(group.missing),
    )


def aggregate_rank(
    hierarchy: HierarchyAbundance,
    *,
    rank: str,
) -> RankAbundance:
    """Aggregate each node's direct mass once at a requested rank.

    A skipped rank becomes unresolved beneath the nearest known ranked
    ancestor above that rank. A deeper assignment does not invent the
    missing ancestor.

    Zero direct mass does not create a display category. Missing direct
    mass does create an explicitly incomplete category.

    total describes established non-overlapping mass, not the reported
    root clade total. These can differ when mass cannot be resolved or
    source rounding discrepancies are present.
    """
    profile = hierarchy.profile
    positions = {item.key: index for index, item in enumerate(profile.ranks)}
    labels = {item.key: item.label for item in profile.ranks}

    if not isinstance(rank, str) or rank not in positions:
        raise ValueError(
            f"Rank aggregation: rank {rank!r} is not declared; "
            f"available ranks are {tuple(positions)!r}"
        )

    nodes = {node.node_id: node for node in profile.nodes}
    root_id = next(node.node_id for node in profile.nodes if node.kind == "root")
    contributions: dict[tuple[str, str], _Contributions] = {}

    for abundance in hierarchy.nodes:
        if abundance.direct == 0:
            continue

        identity = _identity(
            abundance.node_id,
            nodes,
            positions,
            rank,
            labels[rank],
            root_id,
        )
        _add(contributions, identity, abundance)

    categories = tuple(_category(group) for group in contributions.values())
    known_total = _sum(
        [category.known_value for category in categories],
        f"rank {rank!r}",
    )
    complete = all(category.value is not None for category in categories)

    return RankAbundance(
        hierarchy=hierarchy,
        rank=rank,
        categories=categories,
        total=known_total if complete else None,
        known_total=known_total,
        notes=hierarchy.notes,
    )
