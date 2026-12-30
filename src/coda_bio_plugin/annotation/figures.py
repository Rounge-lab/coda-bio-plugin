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
        return theme.colors["muted"]
    return theme.series[reference % len(theme.series)]


def _trace_updates(
    theme: Theme,
    references: tuple[int | None, ...],
) -> TraceUpdates:
    return tuple(
        {
            "fillcolor": _color(theme, reference),
            "line.color": _color(theme, reference),
            "textfont.color": theme.text_on(_color(theme, reference)),
        }
        for reference in references
    )


def _feature_label(feature: AnnotatedFeature) -> str:
    """Prefer a short reported identifier for in-arrow labels."""
    for key in ("gene", "locus_tag", "product"):
        for value in feature.qualifier_values(key):
            if value.strip():
                return value
    return ""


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
        f"{html.escape(label, quote=False)}: {html.escape(value, quote=False)}"
        for label, value in entries
    )


def genomic_ticks(
    length: int,
    tick_step: int | None,
) -> tuple[tuple[float, ...], tuple[str, ...]]:
    """Return boundary-axis positions and one-based base labels."""
    if tick_step is None:
        bases = sorted({round(index * (length - 1) / 4) + 1 for index in range(5)})
    else:
        # Count multiples plus endpoints before constructing the tick array.
        tick_count = (
            length // tick_step + int(tick_step != 1) + int(length % tick_step != 0)
        )
        if tick_count > 1000:
            raise ValueError(
                "Genome annotation: 'tick_step' would generate more than "
                "1000 ticks; choose a larger interval"
            )
        bases = sorted({1, length, *range(tick_step, length + 1, tick_step)})

    return (
        tuple(base - 0.5 for base in bases),
        tuple(str(base) for base in bases),
    )


def build_linear_annotation(
    pair: ThemePair,
    record: AnnotatedRecord,
    selected_features: tuple[AnnotatedFeature, ...],
    layout: LinearLayout,
    *,
    group_by: str,
    tick_step: int | None = None,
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

        label = _feature_label(placed.feature)
        label_part = max(
            placed.parts,
            key=lambda item: item.end - item.start,
        )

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
                    name=html.escape(group.label, quote=False),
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

            # Label the widest part once per feature, not every compound part.
            # Estimate fit at the initial full-record view. Short features
            # retain their complete name in hover instead of overflowing.
            nominal_width = 900 * (part.end - part.start) / record.length
            estimated_text_width = len(label) * 6.5
            if (
                label
                and part == label_part
                and nominal_width >= estimated_text_width + 16
            ):
                figure.add_trace(
                    go.Scatter(
                        x=[(part.start + part.end) / 2],
                        y=[placed.y],
                        mode="text",
                        text=[html.escape(label, quote=False)],
                        textposition="middle center",
                        textfont={
                            "size": 11,
                            "color": pair.light.text_on(color),
                        },
                        name=html.escape(group.label, quote=False),
                        legendgroup=str(groups.index(group)),
                        showlegend=False,
                        hoverinfo="skip",
                        cliponaxis=True,
                    )
                )
                references.append(reference)

    style_figure(
        figure,
        pair.light,
        "Genomic position (bp; one-based labels)",
        "Annotation lanes",
    )
    tick_values, tick_labels = genomic_ticks(record.length, tick_step)
    figure.update_layout(
        autosize=True,
        height=max(360, 230 + layout.lane_count * 36),
        dragmode="pan",
        uirevision=f"annotation:{record.id}",
        xaxis={
            "type": "linear",
            "range": [0, record.length],
            "fixedrange": False,
            "tickmode": "array",
            "tickvals": tick_values,
            "ticktext": tick_labels,
            "rangeslider": {
                "visible": True,
                "range": [0, record.length],
                "thickness": 0.12,
                "bgcolor": pair.light.colors["surface"],
                "bordercolor": pair.light.colors["border"],
                "borderwidth": 1,
                "yaxis": {"rangemode": "match"},
            },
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
        extra_layout=lambda theme: {
            "xaxis.rangeslider.bgcolor": theme.colors["surface"],
            "xaxis.rangeslider.bordercolor": theme.colors["border"],
        },
    )
    return figure, description, binding
