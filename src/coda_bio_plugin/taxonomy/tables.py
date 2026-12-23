"""Complete taxonomy tables preserving source constraints and missingness."""

from workflow_coda.context import RenderContext
from workflow_coda.core.table_parameters import TableValuePolicy
from workflow_coda.core.table_rendering import (
    TableColumn,
    table_html,
)
from workflow_coda.core.table_rendering import (
    TablePolicy as CoreTablePolicy,
)

from ..community.hierarchy import HierarchyAbundance, NodeAbundance
from ..community.model import AbundanceObservation
from ..shared.rendering import TablePolicy


def _number(value: float | None) -> str:
    return "Unavailable" if value is None else str(value)


def _observation_state(
    observation: AbundanceObservation | None,
) -> str:
    if observation is None:
        return "No observation"
    if observation.value is None:
        return "Explicitly unavailable"
    return "Reported"


def _direct_basis(abundance: NodeAbundance) -> str:
    if abundance.has_direct_observation:
        return (
            "Reported"
            if abundance.reported_direct is not None
            else "Explicitly unavailable"
        )
    if abundance.direct_is_residual:
        return "Residual from reported clade total"
    if abundance.direct is not None:
        return "Structural zero"
    return "Not established"


def _columns(dimension: str | None) -> tuple[TableColumn, ...]:
    columns = (
        TableColumn("Node ID", force_text=True),
        TableColumn("Parent ID", force_text=True),
        TableColumn("Node kind", force_text=True),
        TableColumn("Rank", force_text=True),
        TableColumn("Name", force_text=True),
        TableColumn("Taxon ID", force_text=True),
        TableColumn("Taxonomy namespace", force_text=True),
        TableColumn("Feature ID", force_text=True),
        TableColumn("Observation kind", force_text=True),
        TableColumn("Observation state", force_text=True),
        TableColumn("Source abundance text", force_text=True),
        TableColumn("Reported abundance"),
        TableColumn("Reported count", force_text=True),
        TableColumn("Source line", force_text=True),
        TableColumn("Source record ID", force_text=True),
        TableColumn("Reconciled direct abundance"),
        TableColumn("Direct abundance basis", force_text=True),
        TableColumn("Reconciled clade abundance"),
        TableColumn("Established clade lower bound"),
        TableColumn("Units", force_text=True),
        TableColumn("Denominator", force_text=True),
        TableColumn("Profile coverage", force_text=True),
        TableColumn("Source format", force_text=True),
    )
    if dimension is None:
        return columns
    return (TableColumn(dimension, force_text=True), *columns)


def report_rows(
    report: HierarchyAbundance,
    *,
    identity: str | None = None,
) -> tuple[tuple[str, ...], ...]:
    """Retain each node and each supplied direct/clade constraint.

    Nodes without observations receive a structural-only row. Derived
    values repeat on observation rows for the same node; they are not
    additional source constraints.
    """
    profile = report.profile
    abundance_by_id = {item.node_id: item for item in report.nodes}
    observations: dict[str, list[AbundanceObservation]] = {}
    for observation in profile.observations:
        observations.setdefault(observation.node_id, []).append(observation)

    rows: list[tuple[str, ...]] = []
    for node in profile.nodes:
        abundance = abundance_by_id[node.node_id]
        supplied: list[AbundanceObservation | None] = list(
            observations.get(node.node_id, ())
        )
        if not supplied:
            supplied.append(None)

        basis = _direct_basis(abundance)
        for observation in supplied:
            location = observation.location if observation is not None else None
            row = (
                node.node_id,
                node.parent_id or "",
                node.kind,
                node.rank or "",
                node.label,
                node.taxon_id or "",
                node.taxonomy_namespace or "",
                node.feature_id or "",
                observation.kind if observation is not None else "",
                _observation_state(observation),
                (observation.source_text or "" if observation is not None else ""),
                (_number(observation.value) if observation is not None else ""),
                (
                    str(observation.reported_count)
                    if observation is not None
                    and observation.reported_count is not None
                    else ""
                ),
                (
                    str(location.line)
                    if location is not None and location.line is not None
                    else ""
                ),
                (location.record_id or "" if location is not None else ""),
                _number(abundance.direct),
                basis,
                _number(abundance.total),
                str(abundance.known_total),
                profile.units,
                profile.denominator,
                profile.completeness,
                profile.provenance.format,
            )
            rows.append(row if identity is None else (identity, *row))

    return tuple(rows)


def complete_table_html(
    context: RenderContext,
    reports: tuple[tuple[str | None, HierarchyAbundance], ...],
    policy: TablePolicy,
    *,
    dimension: str | None = None,
) -> str:
    """Render identical data columns in single and dimension modes."""
    if dimension is None:
        if any(identity is not None for identity, _report in reports):
            raise ValueError(
                "Single taxonomy tables must not supply dimension identities"
            )
    elif any(identity is None for identity, _report in reports):
        raise ValueError("Multi taxonomy tables require an identity for every profile")

    rows = tuple(
        row
        for identity, report in reports
        for row in report_rows(report, identity=identity)
    )
    return table_html(
        context,
        _columns(dimension),
        rows,
        policy=CoreTablePolicy(
            values=TableValuePolicy(
                round_digits=policy.round_digits,
                keep_default_na=False,
                na_values=("Unavailable",),
            ),
            max_visible_rows=policy.max_visible_rows,
            copy_rows=policy.copy_rows,
        ),
    )
