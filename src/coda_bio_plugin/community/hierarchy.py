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

    known_total is a lower bound established from reported clade totals
    or known non-overlapping mass. It remains available when total is
    unavailable. When total is established, known_total equals total.
    """

    node_id: str
    total: float | None
    direct: float | None
    reported_total: float | None
    reported_direct: float | None
    has_total_observation: bool
    has_direct_observation: bool
    direct_is_residual: bool
    known_total: float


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


def _comparison_allowance(
    left: float,
    right: float,
    source_tolerance: float,
) -> float:
    """Combine source rounding tolerance with a tiny arithmetic allowance.

    Eight representable floating-point steps at the comparison's scale
    accommodate summation/subtraction noise. Unlike a conventional
    relative tolerance, this does not broadly relax abundance checks.

    Source tolerance remains absolute and in the profile's units.
    """
    arithmetic = 8 * max(math.ulp(left), math.ulp(right))
    return max(source_tolerance, arithmetic)


def _tree(
    profile: TaxonomyProfile,
) -> tuple[str, dict[str, list[str]], tuple[str, ...]]:
    children: dict[str, list[str]] = {node.node_id: [] for node in profile.nodes}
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
    allowance = _comparison_allowance(total, child_total, tolerance)

    if difference < -allowance:
        raise _error(
            node_id,
            f"reported clade total {total} is smaller than "
            f"the represented child total {child_total}",
        )

    if difference < 0:
        notes.append(
            f"Node {node_id!r}: a negative residual of {difference} "
            "was treated as zero within the comparison allowance "
            f"of {allowance}; the reported clade total is unchanged."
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
    allowance = _comparison_allowance(total, known_mass, tolerance)

    if known_mass > total and known_mass - total > allowance:
        raise _error(
            node_id,
            f"known direct and child mass {known_mass} exceeds "
            f"reported clade total {total}",
        )

    if children_complete and direct is not None and abs(known_mass - total) > allowance:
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

    children_complete = all(resolved[child].total is not None for child in child_ids)
    known_children = _sum(
        [resolved[child].known_total for child in child_ids],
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
        known_total = reported_total
    else:
        if not has_direct and policy.absent_direct_is_zero:
            direct = 0.0

        known_total = _sum(
            [known_children] + ([direct] if direct is not None else []),
            node_id,
        )

        # Explicitly unavailable clade values remain unavailable even
        # when other observations establish a lower bound or could
        # reconstruct their numerical total.
        if has_total or direct is None or not children_complete:
            total = None
        else:
            total = known_total

    return NodeAbundance(
        node_id=node_id,
        total=total,
        known_total=known_total,
        direct=direct,
        reported_total=reported_total,
        reported_direct=reported_direct,
        has_total_observation=has_total,
        has_direct_observation=has_direct,
        direct_is_residual=residual,
    )


def _check_bound(
    abundance: NodeAbundance,
    maximum: float | None,
    tolerance: float,
) -> None:
    """Check established subtree mass against the supplied units' bound.

    Lower bounds are checked too: an unavailable total cannot hide
    already-established mass exceeding the denominator.
    """
    if maximum is None:
        return

    value = abundance.known_total
    allowance = _comparison_allowance(value, maximum, tolerance)
    if value > maximum and value - maximum > allowance:
        raise _error(
            abundance.node_id,
            f"established subtree mass {value} exceeds "
            f"the units' maximum {maximum} "
            f"(comparison allowance {allowance})",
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

    Established totals and lower bounds must not exceed one for fraction
    profiles or one hundred for percent profiles, apart from the declared
    source tolerance and a small floating-point comparison allowance.
    Count profiles have no universal upper bound.
    """
    validate_profile(profile, bound_tolerance=policy.tolerance)
    _, children, order = _tree(profile)

    observations: dict[tuple[str, str], float | None] = {
        (observation.node_id, observation.kind): observation.value
        for observation in profile.observations
    }
    resolved: dict[str, NodeAbundance] = {}
    notes: list[str] = []

    maximum = {
        "fraction": 1.0,
        "percent": 100.0,
        "count": None,
    }[profile.units]

    for node_id in reversed(order):
        abundance = _reconcile_node(
            node_id,
            children[node_id],
            resolved,
            observations,
            policy,
            notes,
        )
        _check_bound(abundance, maximum, policy.tolerance)
        resolved[node_id] = abundance

    return HierarchyAbundance(
        profile=profile,
        nodes=tuple(resolved[node_id] for node_id in order),
        notes=tuple(notes),
    )
