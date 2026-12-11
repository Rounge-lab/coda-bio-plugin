"""Multi-fastp figures from validated, explicitly selected sections.

Counts and quality scores remain producer-supplied. Content fractions are
converted to percentages. No normalization, interpolation, QC decisions,
or missing-to-zero conversion is performed.
"""

import html
from typing import Any

from workflow_coda.artifact_store import JsonValue
from workflow_coda.theme import Theme, ThemePair

from ..shared.figures import (
    FigureResult,
    TraceUpdates,
    bind_theme,
    plotly,
    style_figure,
)
from .figures import CONTENT_NAMES, filtering_counts
from .multi_rendering import SampleSection
from .parser import FastpFilteringResult, FastpInsertSize, FastpRead

_QUALITY_NAMES = ("mean", "A", "T", "C", "G")
_FILTERING_NAMES = (
    "Passed filter",
    "Low quality",
    "Too many Ns",
    "Too short",
    "Too long",
)


def _label[T](sample: SampleSection[T]) -> str:
    return html.escape(sample.sample.address.binding.value)


def _color(theme: Theme, index: int) -> str:
    return theme.series[index % len(theme.series)]


def _line_updates(
    theme: Theme,
    indices: tuple[int, ...],
) -> TraceUpdates:
    return tuple(
        {
            "line.color": _color(theme, index),
            "marker.color": _color(theme, index),
        }
        for index in indices
    )


def _bar_updates(theme: Theme, count: int) -> TraceUpdates:
    return tuple({"marker.color": _color(theme, index)} for index in range(count))


def _panel_layout(
    theme: Theme,
    count: int,
) -> dict[str, JsonValue]:
    """Theme secondary axes and panel titles without changing ranges."""
    updates: dict[str, JsonValue] = {}
    for index in range(count):
        suffix = "" if index == 0 else str(index + 1)
        for axis in ("xaxis", "yaxis"):
            for property_name in ("gridcolor", "linecolor", "zerolinecolor"):
                updates[f"{axis}{suffix}.{property_name}"] = theme.colors["border"]

        updates[f"annotations[{index}].font.color"] = theme.text_on(
            theme.colors["surface"]
        )
        updates[f"annotations[{index}].font.family"] = theme.font_body
    return updates


def _finish_panels(
    figure: Any,
    pair: ThemePair,
    count: int,
    *,
    x_title: str,
    y_title: str,
) -> None:
    """Initialize all panels, not only the primary axes."""
    style_figure(figure, pair.light, x_title, y_title)
    border = pair.light.colors["border"]
    for update in (figure.update_xaxes, figure.update_yaxes):
        update(
            showgrid=False,
            showline=True,
            gridcolor=border,
            linecolor=border,
            zerolinecolor=border,
            automargin=True,
        )

    figure.update_xaxes(title_text=None)
    figure.update_xaxes(title_text=x_title, row=count, col=1)
    figure.update_yaxes(title_text=y_title)
    figure.update_layout(
        height=count * 250 + 100,
        margin={"t": 65, "b": 70},
    )


def build_filtering_result(
    pair: ThemePair,
    samples: tuple[SampleSection[FastpFilteringResult], ...],
) -> FigureResult:
    """Show absolute supplied counts; optional outcomes remain unavailable."""
    present = tuple(sample for sample in samples if sample.section is not None)
    if not present:
        raise ValueError("Multi-fastp filtering figures require present sections")

    go = plotly(subject="Multi-fastp")
    names = tuple(
        name
        for name in _FILTERING_NAMES
        if any(
            sample.section is not None
            and name in dict(filtering_counts(sample.section))
            for sample in present
        )
    )
    labels = [_label(sample) for sample in present]
    figure = go.Figure()
    for index, name in enumerate(names):
        values: list[int | None] = []
        for sample in present:
            assert sample.section is not None
            values.append(dict(filtering_counts(sample.section)).get(name))
        figure.add_trace(
            go.Bar(
                x=values,
                y=labels,
                name=name,
                orientation="h",
                marker={"color": _color(pair.light, index), "line_width": 0},
                hovertemplate=(
                    "Sample: %{y}<br>"
                    f"Outcome: {html.escape(name)}<br>"
                    "Reads: %{x}<extra></extra>"
                ),
            )
        )

    style_figure(figure, pair.light, "Reads", "Sample")
    figure.update_layout(
        barmode="stack",
        height=max(300, len(present) * 30 + 160),
    )
    figure.update_xaxes(rangemode="tozero")
    figure.update_yaxes(
        type="category",
        categoryorder="array",
        categoryarray=labels,
        autorange="reversed",
    )
    return (
        figure,
        "Reported filtering counts by sample and outcome. "
        "Counts are not normalized or reconciled with summary totals. "
        "Missing optional outcomes are not zero.",
        bind_theme(pair, lambda theme: _bar_updates(theme, len(names))),
    )


def build_insert_size(
    pair: ThemePair,
    samples: tuple[SampleSection[FastpInsertSize], ...],
) -> FigureResult:
    """Compare exact histogram bins with gaps beyond supplied lengths."""
    supplied = tuple(
        (index, sample)
        for index, sample in enumerate(samples)
        if sample.section is not None and sample.section.histogram
    )
    if not supplied:
        raise ValueError("Multi-fastp insert-size figures require histogram bins")

    maximum = max(
        len(sample.section.histogram)
        for _index, sample in supplied
        if sample.section is not None
    )
    go = plotly(subject="Multi-fastp")
    figure = go.Figure()
    for index, sample in supplied:
        assert sample.section is not None
        histogram = sample.section.histogram
        values: list[int | None] = [
            histogram[bin_index] if bin_index < len(histogram) else None
            for bin_index in range(maximum)
        ]
        figure.add_trace(
            go.Scatter(
                x=list(range(maximum)),
                y=values,
                name=_label(sample),
                mode="lines",
                connectgaps=False,
                line={"color": _color(pair.light, index)},
                marker={"color": _color(pair.light, index)},
                hovertemplate=(
                    f"Sample: {_label(sample)}<br>"
                    "Insert size: %{x} bp<br>"
                    "Count: %{y}<extra></extra>"
                ),
            )
        )

    style_figure(figure, pair.light, "Insert size (bp)", "Count")
    figure.update_xaxes(type="linear")
    figure.update_yaxes(rangemode="tozero")
    indices = tuple(index for index, _sample in supplied)
    return (
        figure,
        "Reported insert-size histogram counts by sample. "
        "Unknown counts are not plotted as bins. "
        "Bins beyond a supplied histogram remain gaps.",
        bind_theme(pair, lambda theme: _line_updates(theme, indices)),
    )


def build_quality_curves(
    pair: ThemePair,
    samples: tuple[SampleSection[FastpRead], ...],
) -> FigureResult:
    """Mean first, then separate A, T, C, and G quality panels."""
    supplied = tuple(
        (index, sample)
        for index, sample in enumerate(samples)
        if sample.section is not None and sample.section.total_cycles
    )
    if not supplied:
        raise ValueError("Multi-fastp quality figures require supplied cycles")

    go = plotly(subject="Multi-fastp")
    from plotly.subplots import make_subplots

    count = len(_QUALITY_NAMES)
    figure: Any = make_subplots(
        rows=count,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.045,
        subplot_titles=tuple(
            "Mean quality" if name == "mean" else f"{name} quality"
            for name in _QUALITY_NAMES
        ),
    )
    maximum_cycles = max(
        sample.section.total_cycles
        for _index, sample in supplied
        if sample.section is not None
    )
    maximum_quality = max(
        value
        for _index, sample in supplied
        if sample.section is not None
        for name in _QUALITY_NAMES
        for value in sample.section.quality_curves[name]
    )
    trace_indices: list[int] = []
    for panel, name in enumerate(_QUALITY_NAMES, start=1):
        for index, sample in supplied:
            assert sample.section is not None
            read = sample.section
            values: list[float | None] = [
                read.quality_curves[name][cycle] if cycle < read.total_cycles else None
                for cycle in range(maximum_cycles)
            ]
            figure.add_trace(
                go.Scatter(
                    x=list(range(1, maximum_cycles + 1)),
                    y=values,
                    name=_label(sample),
                    legendgroup=f"sample-{index}",
                    showlegend=panel == 1,
                    mode="lines",
                    connectgaps=False,
                    line={"color": _color(pair.light, index)},
                    marker={"color": _color(pair.light, index)},
                    hovertemplate=(
                        f"Sample: {_label(sample)}<br>"
                        f"Series: {'Mean' if name == 'mean' else name}<br>"
                        "Cycle: %{x}<br>"
                        "Quality score: %{y}<extra></extra>"
                    ),
                ),
                row=panel,
                col=1,
            )
            trace_indices.append(index)

    _finish_panels(
        figure,
        pair,
        count,
        x_title="Cycle",
        y_title="Quality score",
    )
    figure.update_xaxes(
        type="linear",
        dtick=1 if maximum_cycles <= 20 else None,
    )
    figure.update_yaxes(
        range=[0, maximum_quality * 1.05 if maximum_quality > 0 else 1],
    )
    figure.update_layout(legend={"groupclick": "togglegroup"})

    indices = tuple(trace_indices)
    binding = bind_theme(
        pair,
        lambda theme: _line_updates(theme, indices),
        extra_layout=lambda theme: _panel_layout(theme, count),
    )
    figure.update_layout(binding.light.layout)
    return (
        figure,
        "Reported per-cycle quality scores by sample, with mean quality "
        "followed by A, T, C, and G panels. All panels share a quality range. "
        "Missing cycles remain gaps; no QC thresholds are assigned.",
        binding,
    )


def _heatmap_updates(theme: Theme, count: int) -> TraceUpdates:
    ink = theme.text_on(theme.colors["surface"])
    return tuple(
        {
            "colorscale": [
                [0, theme.colors["surface"]],
                [1, _color(theme, index)],
            ],
            "colorbar.tickfont.color": ink,
            "colorbar.tickfont.family": theme.font_body,
            "colorbar.title.font.color": ink,
            "colorbar.title.font.family": theme.font_body,
            "colorbar.outlinecolor": theme.colors["border"],
        }
        for index in range(count)
    )


def build_content_curves(
    pair: ThemePair,
    samples: tuple[SampleSection[FastpRead], ...],
) -> FigureResult:
    """Six independent percentage heatmaps, retaining every selected sample."""
    present = tuple(
        sample
        for sample in samples
        if sample.section is not None and sample.section.total_cycles
    )
    if not present:
        raise ValueError("Multi-fastp content figures require supplied cycles")

    maximum_cycles = max(
        sample.section.total_cycles for sample in present if sample.section is not None
    )
    go = plotly(subject="Multi-fastp")
    from plotly.subplots import make_subplots

    count = len(CONTENT_NAMES)
    panel_height = max(220, len(samples) * 24)
    plot_height = count * panel_height + (count - 1) * 70
    figure: Any = make_subplots(
        rows=count,
        cols=1,
        vertical_spacing=70 / plot_height,
        subplot_titles=tuple(f"{name} content" for name in CONTENT_NAMES),
    )
    labels = [_label(sample) for sample in samples]
    cycles = list(range(1, maximum_cycles + 1))
    for index, name in enumerate(CONTENT_NAMES):
        values: list[list[float | None]] = []
        for sample in samples:
            read = sample.section
            values.append(
                [
                    read.content_curves[name][cycle] * 100
                    if read is not None and cycle < read.total_cycles
                    else None
                    for cycle in range(maximum_cycles)
                ]
            )
        figure.add_trace(
            go.Heatmap(
                x=cycles,
                y=labels,
                z=values,
                zmin=0,
                zmax=100,
                colorscale=[
                    [0, pair.light.colors["surface"]],
                    [1, _color(pair.light, index)],
                ],
                colorbar={"title": {"text": "Percent"}},
                hoverongaps=False,
                hovertemplate=(
                    "Sample: %{y}<br>"
                    f"Series: {name}<br>"
                    "Cycle: %{x}<br>"
                    "Percent: %{z}<extra></extra>"
                ),
            ),
            row=index + 1,
            col=1,
        )
        figure.update_yaxes(
            type="category",
            categoryorder="array",
            categoryarray=labels,
            autorange="reversed",
            row=index + 1,
            col=1,
        )

    _finish_panels(
        figure,
        pair,
        count,
        x_title="Cycle",
        y_title="Sample",
    )
    figure.update_xaxes(type="linear")
    figure.update_layout(height=plot_height + 130)
    for index, trace in enumerate(figure.data):
        suffix = "" if index == 0 else str(index + 1)
        bottom, top = figure.layout[f"yaxis{suffix}"].domain
        trace.update(
            colorbar={
                "len": (top - bottom) * 0.85,
                "y": (top + bottom) / 2,
            }
        )

    binding = bind_theme(
        pair,
        lambda theme: _heatmap_updates(theme, count),
        extra_layout=lambda theme: _panel_layout(theme, count),
    )
    figure.update_layout(binding.light.layout)
    for trace, updates in zip(figure.data, binding.light.traces, strict=True):
        trace.update(updates)

    return (
        figure,
        "Reported A, T, C, G, N, and GC fractions displayed as percentages "
        "in separate sample-by-cycle heatmaps on fixed 0–100 scales. "
        "GC overlaps C and G. Missing sections and cycles remain blank.",
        binding,
    )
