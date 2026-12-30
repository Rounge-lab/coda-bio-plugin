"""Linear and circular Plotly annotation figures with theme updates."""

import html
import math

from Bio.SeqFeature import SeqFeature, UnknownPosition
from workflow_coda.artifact_store import JsonValue
from workflow_coda.theme import Theme, ThemePair

from ..shared.figures import (
    FigureResult,
    TraceUpdates,
    bind_theme,
    plotly,
    style_figure,
)
from .circular import circular_polygon, circular_tracks, genomic_point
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


_TRANSLATION_PREVIEW_LENGTH = 160
_TRANSLATION_LINE_LENGTH = 40


def _location_hover_entries(
    feature: AnnotatedFeature,
    record_length: int,
    part_index: int | None,
) -> list[tuple[str, str]]:
    """Describe nominal coordinates without flattening compound structure."""
    location = feature.source.location
    if location is None:
        return []

    entries: list[tuple[str, str]] = []
    parts = location.parts
    known_endpoints = all(
        not isinstance(part.start, UnknownPosition)
        and not isinstance(part.end, UnknownPosition)
        for part in parts
    )
    entirely_local = all(part.ref is None and part.ref_db is None for part in parts)

    # A common bounding span is meaningful only within one local coordinate
    # system. Remote coordinates remain in the full location representation.
    if known_endpoints and entirely_local:
        start = min(int(part.start) for part in parts)
        end = max(int(part.end) for part in parts)
        if start < end:
            entries.extend(
                (
                    ("Nominal span start", f"{start + 1} bp"),
                    ("Nominal span end", f"{end} bp"),
                )
            )

    if known_endpoints:
        entries.append(
            (
                "Feature length",
                f"{len(location)} bp (sum of parts)",
            )
        )

    if len(parts) > 1 and part_index is not None:
        part = parts[part_index]
        part_feature = AnnotatedFeature(
            feature.source_index,
            SeqFeature(location=part, type=feature.type),
        )
        entries.append(
            (
                "Drawn part",
                f"{part_index + 1} of {len(parts)}: "
                f"{format_location(part_feature, record_length)}",
            )
        )

    return entries


def _translation_hover_entries(
    feature: AnnotatedFeature,
) -> list[tuple[str, str]]:
    """Preview reported translations without computing or modifying them."""
    entries: list[tuple[str, str]] = []
    values = feature.qualifier_values("translation")

    for index, value in enumerate(values, start=1):
        suffix = f" {index}" if len(values) > 1 else ""
        if not value:
            entries.append((f"Reported translation{suffix}", "Empty supplied value"))
            continue

        preview = value[:_TRANSLATION_PREVIEW_LENGTH]
        wrapped = "\n".join(
            preview[offset : offset + _TRANSLATION_LINE_LENGTH]
            for offset in range(0, len(preview), _TRANSLATION_LINE_LENGTH)
        )
        if len(value) > _TRANSLATION_PREVIEW_LENGTH:
            wrapped += (
                f"\n… Showing first {_TRANSLATION_PREVIEW_LENGTH} "
                f"of {len(value)} characters."
            )

        entries.extend(
            (
                (f"Reported translation{suffix}", wrapped),
                (f"Reported translation length{suffix}", f"{len(value)} aa"),
            )
        )

    return entries


def _hover(
    record: AnnotatedRecord,
    feature: AnnotatedFeature,
    group_label: str,
    *,
    fuzzy: bool,
    part_index: int | None = None,
) -> str:
    entries = [
        ("Record", record.id),
        ("Feature", str(feature.source_index)),
        ("Type", feature.type),
        ("Location", format_location(feature, record.length)),
        ("Group", group_label),
    ]
    entries.extend(_location_hover_entries(feature, record.length, part_index))

    for key in ("locus_tag", "gene", "product", "function"):
        values = feature.qualifier_values(key)
        if values:
            entries.append((key, "; ".join(values)))

    entries.extend(_translation_hover_entries(feature))

    if fuzzy:
        entries.append(("Geometry", "Nominal coordinates; fuzzy endpoint"))

    def format_entry(label: str, value: str) -> str:
        is_translation = (
            label == "Reported translation"
            or label.removeprefix("Reported translation ").isdigit()
        )
        separator = "<br>" if is_translation else " "
        escaped_value = html.escape(value, quote=False).replace("\n", "<br>")
        return f"{html.escape(label, quote=False)}:{separator}{escaped_value}"

    return "<br>".join(format_entry(label, value) for label, value in entries)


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
            hover_text = _hover(
                record,
                placed.feature,
                group.label,
                fuzzy=part.fuzzy,
                part_index=part.source_part_index,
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
                    hovertext=hover_text,
                    hoverinfo="text",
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
                        hovertext=[hover_text],
                        hovertemplate="%{hovertext}<extra></extra>",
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
        hovermode="closest",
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


def _circular_trace_updates(
    theme: Theme,
    references: tuple[int | None, ...],
) -> TraceUpdates:
    """Style structural traces separately from feature traces."""
    updates: list[dict[str, JsonValue]] = []
    for reference in references:
        if reference == -1:
            updates.append(
                {
                    "line.color": theme.colors["border"],
                    "textfont.color": theme.colors["muted"],
                }
            )
        else:
            color = _color(theme, reference)
            updates.append(
                {
                    "fillcolor": color,
                    "line.color": color,
                    "textfont.color": theme.text_on(color),
                }
            )
    return tuple(updates)


def circular_ticks(
    length: int,
    tick_step: int | None,
) -> tuple[tuple[float, ...], tuple[str, ...]]:
    """Avoid crowded tick labels where the first and last bases meet."""
    positions, labels = genomic_ticks(length, tick_step)
    kept: list[int] = []

    # Circular endpoints occupy almost the same position. A small angular
    # separation also protects against dense labels around the origin.
    minimum_gap = length * 0.025
    for index, position in enumerate(positions):
        if kept and position - positions[kept[-1]] < minimum_gap:
            continue
        if kept and length - position + positions[kept[0]] < minimum_gap:
            continue
        kept.append(index)

    return (
        tuple(positions[index] for index in kept),
        tuple(labels[index] for index in kept),
    )


def build_circular_annotation(
    pair: ThemePair,
    record: AnnotatedRecord,
    selected_features: tuple[AnnotatedFeature, ...],
    layout: LinearLayout,
    *,
    group_by: str,
    tick_step: int | None = None,
) -> FigureResult:
    """Draw retained local feature parts on concentric circular lanes."""
    if not layout.features:
        raise ValueError("Circular annotation figure requires drawable features")

    go = plotly(subject="Genome annotation")
    figure = go.Figure()
    tracks = circular_tracks(layout)

    groups = ordered_groups(selected_features, group_by)
    references_by_group: dict[tuple[str, ...], int | None] = {}
    next_reference = 0
    for group in groups:
        references_by_group[group.key] = None if group.missing else next_reference
        if not group.missing:
            next_reference += 1

    references: list[int | None] = []
    seen: set[tuple[str, ...]] = set()

    # A separate outer backbone leaves annotation tracks unobstructed.
    backbone_radius = 1.08
    backbone = tuple(
        genomic_point(
            record.length * index / 180,
            backbone_radius,
            record.length,
        )
        for index in range(181)
    )
    figure.add_trace(
        go.Scatter(
            x=[point[0] for point in backbone],
            y=[point[1] for point in backbone],
            mode="lines",
            line={"color": pair.light.colors["border"], "width": 1},
            showlegend=False,
            hoverinfo="skip",
            name="Genomic backbone",
        )
    )
    references.append(-1)

    tick_positions, tick_labels = circular_ticks(record.length, tick_step)
    tick_x: list[float | None] = []
    tick_y: list[float | None] = []
    for position in tick_positions:
        inner = genomic_point(position, backbone_radius, record.length)
        outer = genomic_point(position, 1.12, record.length)
        tick_x.extend((inner[0], outer[0], None))
        tick_y.extend((inner[1], outer[1], None))

    figure.add_trace(
        go.Scatter(
            x=tick_x,
            y=tick_y,
            mode="lines",
            line={"color": pair.light.colors["border"], "width": 1},
            showlegend=False,
            hoverinfo="skip",
            name="Genomic ticks",
        )
    )
    references.append(-1)

    tick_points = tuple(
        genomic_point(position, 1.19, record.length) for position in tick_positions
    )
    figure.add_trace(
        go.Scatter(
            x=[point[0] for point in tick_points],
            y=[point[1] for point in tick_points],
            mode="text",
            text=tick_labels,
            textfont={"size": 11, "color": pair.light.colors["muted"]},
            showlegend=False,
            hoverinfo="skip",
            name="Genomic positions",
        )
    )
    references.append(-1)

    for placed in layout.features:
        group = feature_group(placed.feature, group_by)
        reference = references_by_group[group.key]
        color = _color(pair.light, reference)
        legend_group = str(groups.index(group))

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
            x, y = circular_polygon(
                part,
                placed.y,
                length=record.length,
                tracks=tracks,
                direction=direction,
                head_length=max(1.0, record.length * 0.008),
            )
            hover_text = _hover(
                record,
                placed.feature,
                group.label,
                fuzzy=part.fuzzy,
                part_index=part.source_part_index,
            )
            figure.add_trace(
                go.Scatter(
                    x=x,
                    y=y,
                    mode="lines",
                    fill="toself",
                    fillcolor=color,
                    line={"color": color, "width": 1},
                    name=html.escape(group.label, quote=False),
                    legendgroup=legend_group,
                    showlegend=group.key not in seen,
                    hoveron="fills",
                    hovertext=hover_text,
                    hoverinfo="text",
                )
            )
            seen.add(group.key)
            references.append(reference)

            midpoint = (part.start + part.end) / 2
            radius = tracks.radius(placed.y)
            angle = math.tau * midpoint / record.length

            # Conservative initial-view fit estimate. Horizontal text needs
            # both horizontal and vertical space inside the curved feature.
            radius_pixels = 220
            arc_pixels = (
                radius_pixels
                * radius
                * math.tau
                * (part.end - part.start)
                / record.length
            )
            thickness_pixels = radius_pixels * tracks.track_step * 0.64
            estimated_width = len(label) * 6.5 + 12
            horizontal_space = arc_pixels * abs(
                math.cos(angle)
            ) + thickness_pixels * abs(math.sin(angle))
            vertical_space = arc_pixels * abs(math.sin(angle)) + thickness_pixels * abs(
                math.cos(angle)
            )
            if (
                label
                and part == label_part
                and horizontal_space >= estimated_width
                and vertical_space >= 16
                and thickness_pixels >= 12
            ):
                label_x, label_y = genomic_point(midpoint, radius, record.length)
                figure.add_trace(
                    go.Scatter(
                        x=[label_x],
                        y=[label_y],
                        mode="text",
                        text=[html.escape(label, quote=False)],
                        textposition="middle center",
                        textfont={
                            "size": 11,
                            "color": pair.light.text_on(color),
                        },
                        name=html.escape(group.label, quote=False),
                        legendgroup=legend_group,
                        showlegend=False,
                        hovertext=[hover_text],
                        hovertemplate="%{hovertext}<extra></extra>",
                        cliponaxis=True,
                    )
                )
                references.append(reference)

    style_figure(figure, pair.light, "", "")
    figure.update_layout(
        autosize=True,
        height=650,
        dragmode="pan",
        hovermode="closest",
        uirevision=f"annotation:circular:{record.id}",
        xaxis={
            "type": "linear",
            "range": [-1.3, 1.3],
            "visible": False,
            "fixedrange": False,
            "constrain": "domain",
            "rangeslider": {"visible": False},
        },
        yaxis={
            "type": "linear",
            "range": [-1.3, 1.3],
            "visible": False,
            "fixedrange": False,
            "scaleanchor": "x",
            "scaleratio": 1,
            "constrain": "domain",
        },
        legend={"groupclick": "togglegroup"},
        margin={"l": 30, "r": 30, "t": 30, "b": 30},
    )
    description = (
        f"Circular presentation of record {record.id}: "
        f"{record.length} bp; {len(layout.features)} drawable source "
        f"features in {layout.lane_count} concentric lanes. "
        "Genomic coordinates increase clockwise from twelve o'clock. "
        "Compound locations retain separate parts. "
        "Reported topology is not inferred from this presentation."
    )
    binding = bind_theme(
        pair,
        lambda theme: _circular_trace_updates(theme, tuple(references)),
    )
    return figure, description, binding
