"""Complete taxonomy tables preserving source constraints and missingness."""

from decimal import Decimal

from workflow_coda.context import RenderContext
from workflow_coda.core.table_decoration import TableDecoration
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
from ..shared.rendering import TablePolicy, disclosure_html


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
    for supplied_observation in profile.observations:
        observations.setdefault(supplied_observation.node_id, []).append(
            supplied_observation
        )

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


def _reported_table_html(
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


def _summary_columns(
    dimension: str | None,
) -> tuple[TableColumn, ...]:
    columns = (
        TableColumn("Lineage", force_text=True),
        TableColumn("Name", force_text=True),
        TableColumn("Rank", force_text=True),
        TableColumn("Node type", force_text=True),
        TableColumn("Feature ID", force_text=True),
        TableColumn("Direct abundance"),
        TableColumn("Clade abundance"),
        TableColumn("Direct-value basis", force_text=True),
        TableColumn("Units", force_text=True),
    )
    if dimension is None:
        return columns
    return (TableColumn(dimension, force_text=True), *columns)


def _summary_rows(
    report: HierarchyAbundance,
    *,
    identity: str | None,
) -> tuple[tuple[str, ...], ...]:
    """Display each node once, in reconciled hierarchy order."""
    nodes = {node.node_id: node for node in report.profile.nodes}
    rank_labels = {rank.key: rank.label for rank in report.profile.ranks}
    lineages: dict[str, tuple[str, ...]] = {}
    kinds = {
        "root": "Profile root",
        "taxon": "Taxon",
        "feature": "Feature",
        "record": "Source record",
        "unknown": "Unknown taxonomy",
    }
    rows: list[tuple[str, ...]] = []

    for abundance in report.nodes:
        node = nodes[abundance.node_id]
        parent_lineage = lineages[node.parent_id] if node.parent_id is not None else ()
        lineage = (
            (*parent_lineage, node.label) if node.kind == "taxon" else parent_lineage
        )
        lineages[node.node_id] = lineage

        row = (
            " › ".join(lineage),
            node.label,
            (
                rank_labels.get(node.rank, node.rank)
                if node.rank is not None
                else "Not applicable"
            ),
            kinds[node.kind],
            node.feature_id or "",
            _number(abundance.direct),
            _number(abundance.total),
            _direct_basis(abundance),
            report.profile.units,
        )
        rows.append(row if identity is None else (identity, *row))

    return tuple(rows)


def _summary_decoration(
    reports: tuple[tuple[str | None, HierarchyAbundance], ...],
) -> TableDecoration | None:
    """Decorate comparable abundance columns, never mixed units."""
    units = {report.profile.units for _identity, report in reports}
    if len(units) != 1:
        return None

    unit = next(iter(units))
    labels = ("Direct abundance", "Clade abundance")
    maxima: tuple[tuple[str, Decimal], ...] = ()

    if unit in ("fraction", "percent"):
        maximum = Decimal("1" if unit == "fraction" else "100")
        # Preserve supplied, unnormalized totals above the nominal bound.
        observed = [
            value
            for _identity, report in reports
            for abundance in report.nodes
            for value in (abundance.direct, abundance.total)
            if value is not None
        ]
        if observed:
            maximum = max(maximum, Decimal(str(max(observed))))
        maxima = tuple((label, maximum) for label in labels)

    # Count columns use core's observed column maxima.
    return TableDecoration(
        columns=labels,
        column_maxima=maxima,
        column_colors=tuple((label, "series-1") for label in labels),
    )


def complete_table_html(
    context: RenderContext,
    reports: tuple[tuple[str | None, HierarchyAbundance], ...],
    policy: TablePolicy,
    *,
    dimension: str | None = None,
) -> str:
    """Render readable node rows and retain complete source details."""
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
        for row in _summary_rows(report, identity=identity)
    )
    summary = table_html(
        context,
        _summary_columns(dimension),
        rows,
        policy=CoreTablePolicy(
            values=TableValuePolicy(
                round_digits=policy.round_digits,
                keep_default_na=False,
                na_values=("Unavailable",),
            ),
            max_visible_rows=policy.max_visible_rows,
            copy_rows=policy.copy_rows,
            decoration=_summary_decoration(reports),
        ),
    )
    details = _reported_table_html(
        context,
        reports,
        policy,
        dimension=dimension,
    )
    return summary + disclosure_html(
        context,
        "Complete reported observations and source details",
        (
            '<p class="coda-bio__explanation">'
            "Reported direct and clade observations are separate constraints. "
            "Reconciled values repeat on observation rows and must not be "
            "summed across this detail table."
            "</p>" + details
        ),
        namespace="coda-bio",
    )
