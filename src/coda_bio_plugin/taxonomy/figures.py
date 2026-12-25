"""Single-profile taxonomy figures with presentation-only theme bindings."""

import html

from workflow_coda.artifact_store import JsonValue
from workflow_coda.theme import Theme, ThemePair

from ..community.hierarchy import HierarchyAbundance
from ..shared.figures import (
    FigureResult,
    TraceUpdates,
    bind_theme,
    plotly,
    style_figure,
)


def sunburst_unavailable_message(
    component_id: str,
    report: HierarchyAbundance,
) -> str | None:
    """Require established direct and clade values for this first view."""
    missing = tuple(
        abundance.node_id
        for abundance in report.nodes
        if abundance.direct is None or abundance.total is None
    )
    if not missing:
        return None
    return (
        f"{component_id}: a complete sunburst cannot be established; "
        f"{len(missing)} hierarchy nodes have unavailable direct or "
        "clade abundance. Use bio.taxonomy_table to inspect the "
        "reported observations and established lower bounds."
    )


def _references(
    pair: ThemePair,
    report: HierarchyAbundance,
    *,
    color_rank: str,
) -> tuple[str, ...]:
    """Color selected-rank taxa and inherit their colors below them.

    Nodes above the selected rank, skipped-rank branches, and explicit
    unknown taxonomy remain muted until an actual color anchor exists.
    """
    nodes = {node.node_id: node for node in report.profile.nodes}
    references: dict[str, str] = {}
    assigned_index = 0
    palette_length = len(pair.light.series)

    for abundance in report.nodes:
        node = nodes[abundance.node_id]
        inherited = (
            references[node.parent_id] if node.parent_id is not None else "muted"
        )

        if node.kind in ("root", "unknown"):
            reference = "muted"
        elif node.kind == "taxon" and node.rank == color_rank:
            reference = f"series-{assigned_index % palette_length + 1}"
            assigned_index += 1
        else:
            reference = inherited

        references[node.node_id] = reference

    return tuple(references[abundance.node_id] for abundance in report.nodes)


def _trace_updates(
    theme: Theme,
    references: tuple[str, ...],
) -> TraceUpdates:
    colors: list[JsonValue] = [
        theme.resolve_color("bio.taxonomy_sunburst", reference)
        for reference in references
    ]
    return (
        {
            "marker.colors": colors,
            "marker.line.color": theme.colors["surface"],
            "insidetextfont.color": [
                theme.text_on(theme.resolve_color("bio.taxonomy_sunburst", reference))
                for reference in references
            ],
            "insidetextfont.family": theme.font_body,
            "outsidetextfont.color": theme.text_on(theme.colors["surface"]),
            "outsidetextfont.family": theme.font_body,
        },
    )


def build_sunburst(
    pair: ThemePair,
    report: HierarchyAbundance,
    *,
    color_rank: str,
) -> FigureResult:
    """Draw each established direct contribution once.

    Plotly's remainder mode computes sector areas from direct values
    and descendants. Reported clade totals are hover information, not
    additional plotted mass.
    """
    rank_keys = tuple(rank.key for rank in report.profile.ranks)
    if color_rank not in rank_keys:
        raise ValueError(
            f"Taxonomy sunburst: color_rank {color_rank!r} is not "
            f"declared; available ranks are {rank_keys!r}"
        )
    if sunburst_unavailable_message("bio.taxonomy_sunburst", report):
        raise ValueError("Taxonomy sunburst requires established hierarchy abundance")
    if not any(
        abundance.direct is not None and abundance.direct > 0
        for abundance in report.nodes
    ):
        raise ValueError("Taxonomy sunburst requires positive direct mass")

    go = plotly(subject="Taxonomy")
    nodes = {node.node_id: node for node in report.profile.nodes}
    references = _references(pair, report, color_rank=color_rank)
    binding = bind_theme(
        pair,
        lambda theme: _trace_updates(theme, references),
    )

    values: list[float] = []
    customdata: list[list[str]] = []
    for abundance in report.nodes:
        assert abundance.direct is not None
        assert abundance.total is not None
        node = nodes[abundance.node_id]
        values.append(abundance.direct)

        if abundance.has_direct_observation:
            basis = "Reported direct abundance"
        elif abundance.direct_is_residual:
            basis = "Residual not resolved into supplied children"
        else:
            basis = "Structural zero"

        customdata.append(
            [
                html.escape(node.kind),
                html.escape(node.rank or "Not supplied"),
                str(abundance.direct),
                html.escape(basis),
                str(abundance.total),
                (
                    str(abundance.reported_total)
                    if abundance.reported_total is not None
                    else "No reported clade observation"
                ),
            ]
        )

    units = html.escape(report.profile.units)
    figure = go.Figure(
        go.Sunburst(
            ids=[abundance.node_id for abundance in report.nodes],
            labels=[
                html.escape(nodes[abundance.node_id].label)
                for abundance in report.nodes
            ],
            parents=[
                nodes[abundance.node_id].parent_id or "" for abundance in report.nodes
            ],
            values=values,
            branchvalues="remainder",
            sort=False,
            customdata=customdata,
            textinfo="label",
            marker={"line": {"width": 1}},
            hovertemplate=(
                "%{label}<br>"
                "Node kind: %{customdata[0]}<br>"
                "Rank: %{customdata[1]}<br>"
                f"Direct abundance ({units}): %{{customdata[2]}}<br>"
                "Direct basis: %{customdata[3]}<br>"
                f"Reconciled clade abundance ({units}): "
                "%{customdata[4]}<br>"
                "Reported clade observation: %{customdata[5]}"
                "<extra></extra>"
            ),
        )
    )
    style_figure(figure, pair.light, "", "")
    figure.update_layout(
        height=520,
        margin={"t": 20, "r": 20, "b": 20, "l": 20},
        xaxis={"visible": False},
        yaxis={"visible": False},
    )
    for trace, updates in zip(figure.data, binding.light.traces, strict=True):
        trace.update(updates)

    description = (
        "Sunburst of one supplied taxonomy profile, "
        f"{len(report.nodes)} hierarchy nodes, in "
        f"{report.profile.units}. Sector areas represent "
        "non-overlapping direct abundance and its descendants; "
        "native navigation explores the supplied hierarchy."
    )
    return figure, description, binding
