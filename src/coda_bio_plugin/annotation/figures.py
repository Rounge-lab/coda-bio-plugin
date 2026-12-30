"""Linear Plotly annotation arrows with presentation-only theme updates."""

import html

from workflow_coda.theme import Theme, ThemePair

from ..shared.figures import (
    FigureResult,
    TraceUpdates,
    bind_theme,
    plotly,
    style_figure,
)
from .grouping import feature_group, ordered_groups
from .layout import LinearLayout, arrow_polygon
from .locations import format_location
from .model import AnnotatedFeature, AnnotatedRecord


def _color(theme: Theme, reference: int | None) -> str:
    if reference is None:
        return theme.colors["border"]
    return theme.series[reference % len(theme.series)]


def _trace_updates(
    theme: Theme,
    references: tuple[int | None, ...],
) -> TraceUpdates:
    return tuple(
        {
            "fillcolor": _color(theme, reference),
            "line.color": _color(theme, reference),
        }
        for reference in references
    )


def _hover(
    record: AnnotatedRecord,
    feature: AnnotatedFeature,
    group_label: str,
    *,
    fuzzy: bool,
) -> str:
    entries = [
        ("Record", record.id),
        ("Feature", str(feature.source_index)),
        ("Type", feature.type),
        ("Location", format_location(feature, record.length)),
        ("Group", group_label),
    ]
    for key in ("locus_tag", "gene", "product", "function"):
        values = feature.qualifier_values(key)
        if values:
            entries.append((key, "; ".join(values)))
    if fuzzy:
        entries.append(("Geometry", "Nominal coordinates; fuzzy endpoint"))
    return "<br>".join(
        f"{html.escape(label)}: {html.escape(value)}" for label, value in entries
    )


def build_linear_annotation(
    pair: ThemePair,
    record: AnnotatedRecord,
    selected_features: tuple[AnnotatedFeature, ...],
    layout: LinearLayout,
    *,
    group_by: str,
) -> FigureResult:
    """Draw local interval parts without flattening compound locations."""
    if not layout.features:
        raise ValueError("Linear annotation figure requires drawable features")

    go = plotly(subject="Genome annotation")
    figure = go.Figure()
    groups = ordered_groups(selected_features, group_by)
    references_by_group: dict[tuple[str, ...], int | None] = {}
    next_reference = 0
    for group in groups:
        references_by_group[group.key] = None if group.missing else next_reference
        if not group.missing:
            next_reference += 1

    references: list[int | None] = []
    seen: set[tuple[str, ...]] = set()

    for placed in layout.features:
        group = feature_group(placed.feature, group_by)
        reference = references_by_group[group.key]
        location = placed.feature.source.location
        assert location is not None
        terminal_index = len(location.parts) - 1

        for part in placed.parts:
            direction = (
                placed.direction if part.source_part_index == terminal_index else 0
            )
            x, y = arrow_polygon(
                part,
                placed.y,
                direction=direction,
                head_length=max(1.0, record.length * 0.008),
            )
            color = _color(pair.light, reference)
            figure.add_trace(
                go.Scatter(
                    x=x,
                    y=y,
                    mode="lines",
                    fill="toself",
                    fillcolor=color,
                    line={"color": color, "width": 1},
                    name=html.escape(group.label),
                    legendgroup=str(groups.index(group)),
                    showlegend=group.key not in seen,
                    hoveron="fills",
                    hovertemplate=(
                        _hover(
                            record,
                            placed.feature,
                            group.label,
                            fuzzy=part.fuzzy,
                        )
                        + "<extra></extra>"
                    ),
                )
            )
            seen.add(group.key)
            references.append(reference)

    style_figure(
        figure,
        pair.light,
        "Genomic position (bp; one-based labels)",
        "Annotation lanes",
    )
    tick_positions = sorted(
        {round(index * (record.length - 1) / 4) for index in range(5)}
    )
    figure.update_layout(
        height=max(280, 150 + layout.lane_count * 36),
        dragmode="pan",
        uirevision=f"annotation:{record.id}",
        xaxis={
            "type": "linear",
            "range": [0, record.length],
            "tickmode": "array",
            "tickvals": [position + 0.5 for position in tick_positions],
            "ticktext": [str(position + 1) for position in tick_positions],
        },
        yaxis={
            "range": [-0.8, layout.lane_count - 0.2],
            "fixedrange": True,
            "showticklabels": False,
            "showline": False,
            "zeroline": False,
        },
        margin={"l": 30, "r": 20, "t": 20, "b": 60},
    )
    description = (
        f"Linear annotation of record {record.id}: "
        f"{record.length} bp; {len(layout.features)} drawable source "
        f"features in {layout.lane_count} lanes. "
        "Compound locations retain separate parts. "
        "Feature arrows indicate reported strand direction."
    )
    binding = bind_theme(
        pair,
        lambda theme: _trace_updates(theme, tuple(references)),
    )
    return figure, description, binding
