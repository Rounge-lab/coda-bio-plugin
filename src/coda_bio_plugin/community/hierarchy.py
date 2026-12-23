"""Reconcile reported observations into a hierarchy abundance view.

Values remain in the profile's supplied units. This module does not
normalize values or modify reported observations.

Residual mass describes abundance not resolved into supplied children.
It is not automatically biological unclassification.
"""

import math
from dataclasses import dataclass

from .model import TaxonomyProfile
from .validation import CommunityValidationError, validate_profile


@dataclass(frozen=True, slots=True, kw_only=True)
class ReconciliationPolicy:
    """Adapter-established interpretation of absent direct observations.

    absent_direct_is_zero applies only to absent records, never records
    whose supplied value is None.

    tolerance is absolute and expressed in the profile's supplied units.
    It accommodates rounding differences during reconciliation.
    """

    absent_direct_is_zero: bool
    tolerance: float = 0.0

    def __post_init__(self) -> None:
        if type(self.absent_direct_is_zero) is not bool:
            raise ValueError("absent_direct_is_zero must be a boolean")
        if (
            isinstance(self.tolerance, bool)
            or not isinstance(self.tolerance, (int, float))
            or not math.isfinite(self.tolerance)
            or self.tolerance < 0
        ):
            raise ValueError("reconciliation tolerance must be finite and non-negative")


@dataclass(frozen=True, slots=True, kw_only=True)
class NodeAbundance:
    """Reconciled abundance for one node.

    total includes descendants. direct is non-overlapping mass at this
    node, whether reported, inferred as residual, or structurally zero.

    None indicates a value that cannot be established from the input.

    reported_total and reported_direct preserve source constraints;
    presence flags distinguish absent records from explicit missingness.
    """

    node_id: str
    total: float | None
    direct: float | None
    reported_total: float | None
    reported_direct: float | None
    has_total_observation: bool
    has_direct_observation: bool
    direct_is_residual: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class HierarchyAbundance:
    """A parent-before-child hierarchy view in the original units."""

    profile: TaxonomyProfile
    nodes: tuple[NodeAbundance, ...]
    notes: tuple[str, ...] = ()


def _error(node_id: str, message: str) -> CommunityValidationError:
    return CommunityValidationError(f"Community profile: node {node_id!r}: {message}")


def _sum(values: list[float], node_id: str) -> float:
    try:
        result = math.fsum(values)
    except OverflowError as exc:
        raise _error(node_id, "abundance sum overflows") from exc
    if not math.isfinite(result):
        raise _error(node_id, "abundance sum is not finite")
    return result


def _tree(
    profile: TaxonomyProfile,
) -> tuple[str, dict[str, list[str]], tuple[str, ...]]:
    children = {node.node_id: [] for node in profile.nodes}
    root: str | None = None

    for node in profile.nodes:
        if node.parent_id is None:
            root = node.node_id
        else:
            children[node.parent_id].append(node.node_id)

    assert root is not None  # validated profile
    order: list[str] = []
    pending = [root]
    while pending:
        node_id = pending.pop()
        order.append(node_id)
        pending.extend(reversed(children[node_id]))

    return root, children, tuple(order)


def _residual(
    node_id: str,
    total: float,
    child_total: float,
    tolerance: float,
    notes: list[str],
) -> float:
    difference = total - child_total
    if difference < -tolerance:
        raise _error(
            node_id,
            f"reported clade total {total} is smaller than "
            f"the represented child total {child_total}",
        )
    if difference < 0:
        notes.append(
            f"Node {node_id!r}: a negative residual of {difference} "
            "was treated as zero within the adapter's rounding tolerance; "
            "the reported clade total is unchanged."
        )
        return 0.0
    return difference


def _check_constraints(
    node_id: str,
    total: float,
    direct: float | None,
    known_children: float,
    children_complete: bool,
    tolerance: float,
) -> None:
    known_mass = _sum(
        [known_children] + ([direct] if direct is not None else []),
        node_id,
    )
    if known_mass > total + tolerance:
        raise _error(
            node_id,
            f"known direct and child mass {known_mass} exceeds "
            f"reported clade total {total}",
        )
    if children_complete and direct is not None and abs(known_mass - total) > tolerance:
        raise _error(
            node_id,
            f"reported direct and child mass {known_mass} does not match "
            f"reported clade total {total}",
        )


def _reconcile_node(
    node_id: str,
    child_ids: list[str],
    resolved: dict[str, NodeAbundance],
    observations: dict[tuple[str, str], float | None],
    policy: ReconciliationPolicy,
    notes: list[str],
) -> NodeAbundance:
    direct_key = (node_id, "direct")
    total_key = (node_id, "clade")
    has_direct = direct_key in observations
    has_total = total_key in observations
    reported_direct = observations.get(direct_key)
    reported_total = observations.get(total_key)

    child_values = [resolved[child].total for child in child_ids]
    children_complete = all(value is not None for value in child_values)
    known_children = _sum(
        [value for value in child_values if value is not None],
        node_id,
    )

    direct = reported_direct
    residual = False

    if reported_total is not None:
        _check_constraints(
            node_id,
            reported_total,
            direct,
            known_children,
            children_complete,
            policy.tolerance,
        )
        if not has_direct and children_complete:
            direct = _residual(
                node_id,
                reported_total,
                known_children,
                policy.tolerance,
                notes,
            )
            residual = True
        total = reported_total
    else:
        if not has_direct and policy.absent_direct_is_zero:
            direct = 0.0

        # Explicitly unavailable clade values remain unavailable even
        # when another set of observations could reconstruct a total.
        if has_total or direct is None or not children_complete:
            total = None
        else:
            total = _sum([direct, known_children], node_id)

    return NodeAbundance(
        node_id=node_id,
        total=total,
        direct=direct,
        reported_total=reported_total,
        reported_direct=reported_direct,
        has_total_observation=has_total,
        has_direct_observation=has_direct,
        direct_is_residual=residual,
    )


def build_hierarchy(
    profile: TaxonomyProfile,
    *,
    policy: ReconciliationPolicy,
) -> HierarchyAbundance:
    """Build a validated hierarchy view without normalizing abundance.

    A supplied clade total takes precedence as that node's reported total.
    Missing direct records can become residual mass when all immediate
    child totals are known.

    Explicitly missing direct records never become residuals or zeros.
    Explicitly missing clade records remain missing totals.

    The resulting view may contain missing values. Visualization
    capability checks must decide whether a complete drawable hierarchy
    can be constructed.
    """
    validate_profile(profile, bound_tolerance=policy.tolerance)
    _, children, order = _tree(profile)

    observations: dict[tuple[str, str], float | None] = {
        (observation.node_id, observation.kind): observation.value
        for observation in profile.observations
    }
    resolved: dict[str, NodeAbundance] = {}
    notes: list[str] = []

    for node_id in reversed(order):
        resolved[node_id] = _reconcile_node(
            node_id,
            children[node_id],
            resolved,
            observations,
            policy,
            notes,
        )

    return HierarchyAbundance(
        profile=profile,
        nodes=tuple(resolved[node_id] for node_id in order),
        notes=tuple(notes),
    )
