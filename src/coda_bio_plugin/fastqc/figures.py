"""Plotly figure construction for parsed FastQC modules.

The figures use the aggregated values in the artifact as supplied. No
observations, theoretical distributions, or QC judgments are invented.

Each builder constructs figure data once and returns paired presentation
updates for light and dark mode. Theme changes preserve axis policy,
supplied data, and reader interaction state.
"""

import html
import math
from collections.abc import Callable

from workflow_coda.artifact_store import JsonValue
from workflow_coda.theme import FigureTheme, Theme, ThemePair

from ..shared.figures import (
    AxisRange,
    FigureResult,
    TraceStyler,
    TraceUpdates,
    bind_theme,
    plotly,
    style_figure,
)
from .parser import FastqcModule
from .rendering import STATUS_PRESENTATION


def _values(module: FastqcModule, name: str) -> list[str]:
    index = module.header.index(name)
    return [row[index] for row in module.rows]


def _numbers(module: FastqcModule, name: str) -> list[float]:
    return [float(value) for value in _values(module, name)]


def _labels(module: FastqcModule, name: str) -> list[str]:
    return [html.escape(value) for value in _values(module, name)]


def _status(module: FastqcModule) -> str:
    return STATUS_PRESENTATION[module.status][2]


def _status_color(theme: Theme, module: FastqcModule) -> str:
    return theme.colors[STATUS_PRESENTATION[module.status][1]]


def _quality_band_layout(theme: Theme) -> dict[str, JsonValue]:
    return {
        f"shapes[{index}].fillcolor": theme.colors[token]
        for index, token in enumerate(("danger", "warning", "success"))
    }


def _binding(
    pair: ThemePair,
    trace_style: TraceStyler,
    *,
    quality_bands: bool = False,
) -> FigureTheme:
    return bind_theme(
        pair,
        trace_style,
        extra_layout=_quality_band_layout if quality_bands else None,
    )


def _quality_trace_updates(theme: Theme) -> TraceUpdates:
    """Match the quality box followed by the reported mean trace."""
    ink = theme.text_on(theme.colors["surface"])
    return (
        {
            "line.color": ink,
            "fillcolor": "rgba(0, 0, 0, 0)",
        },
        {
            "marker.color": ink,
            "line.color": theme.series[1],
        },
    )


def _duplication_trace_updates(theme: Theme) -> TraceUpdates:
    """Match the two grouped duplication traces in declaration order."""
    return (
        {"marker.color": theme.series[0]},
        {"marker.color": theme.series[1]},
    )


def _bar_trace_updates(theme: Theme, module: FastqcModule) -> TraceUpdates:
    """One trace colored by the producer's reported status."""
    return ({"marker.color": _status_color(theme, module)},)


def _heatmap_trace_updates(theme: Theme, module: FastqcModule) -> TraceUpdates:
    """One percentage heatmap, including its colorbar presentation."""
    ink = theme.text_on(theme.colors["surface"])
    return (
        {
            "colorscale": [
                [0, theme.colors["surface"]],
                [1, _status_color(theme, module)],
            ],
            "colorbar.tickfont.color": ink,
            "colorbar.tickfont.family": theme.font_body,
            "colorbar.title.font.color": ink,
            "colorbar.title.font.family": theme.font_body,
            "colorbar.outlinecolor": theme.colors["border"],
        },
    )


def _description(module: FastqcModule, kind: str, subject: str) -> str:
    return (
        f"{kind} of {subject}, {len(module.rows)} supplied bins; "
        f"reported FastQC status: {_status(module)}"
    )


def build_per_base_sequence_quality(
    pair: ThemePair, module: FastqcModule
) -> FigureResult:
    """Precomputed quality boxes and the reported mean line."""
    go = plotly(subject="FastQC")
    theme = pair.light
    bins = _labels(module, "Base")
    q1 = _numbers(module, "Lower Quartile")
    median = _numbers(module, "Median")
    q3 = _numbers(module, "Upper Quartile")
    lower = _numbers(module, "10th Percentile")
    upper = _numbers(module, "90th Percentile")
    mean = _numbers(module, "Mean")
    all_values = q1 + median + q3 + lower + upper + mean
    minimum = min(0.0, min(all_values))
    maximum = max(40.0, max(all_values))
    padding = max((maximum - minimum) * 0.05, 1.0)
    low = minimum - padding if minimum < 0 else minimum
    high = maximum + padding if maximum > 40 else maximum

    figure = go.Figure()
    figure.add_trace(
        go.Box(
            x=bins,
            q1=q1,
            median=median,
            q3=q3,
            lowerfence=lower,
            upperfence=upper,
            boxpoints=False,
            name="Quality percentiles",
            line={"color": theme.text_on(theme.colors["surface"]), "width": 1.2},
            fillcolor="rgba(0, 0, 0, 0)",
        )
    )
    figure.add_trace(
        go.Scatter(
            x=bins,
            y=mean,
            mode="lines+markers",
            name="Mean",
            marker={"color": theme.text_on(theme.colors["surface"])},
            line={"color": theme.series[1]},
        )
    )
    for bottom, top, token in (
        (low, 20, "danger"),
        (20, 28, "warning"),
        (28, high, "success"),
    ):
        figure.add_hrect(
            y0=bottom,
            y1=top,
            fillcolor=theme.colors[token],
            opacity=0.15,
            line_width=0,
            layer="below",
        )
    style_figure(figure, theme, "Base", "Quality score")
    figure.update_xaxes(type="category", categoryorder="array", categoryarray=bins)
    figure.update_yaxes(range=[low, high])
    description = _description(
        module, "Box plot and mean line", "per-base sequence quality"
    )
    return (
        figure,
        description,
        _binding(pair, _quality_trace_updates, quality_bands=True),
    )


def _bar(
    pair: ThemePair,
    module: FastqcModule,
    *,
    x_column: str,
    y_column: str,
    subject: str,
    categorical: bool,
    count: bool,
    x_range: AxisRange | None = None,
    y_range: AxisRange | None = None,
    x_fixed: bool = False,
    y_fixed: bool = False,
    quality_bands: bool = False,
) -> FigureResult:
    go = plotly(subject="FastQC")
    theme = pair.light

    x: list[str] | list[float]
    x = _labels(module, x_column) if categorical else _numbers(module, x_column)
    y = _numbers(module, y_column)

    figure = go.Figure(
        go.Bar(
            x=x,
            y=y,
            marker={"color": _status_color(theme, module), "line_width": 0},
        )
    )

    figure.update_layout(bargap=0, bargroupgap=0)
    style_figure(figure, theme, x_column, "Percent" if not count else y_column)

    figure.update_xaxes(
        type="category" if categorical else "linear",
        categoryorder="array" if categorical else None,
        categoryarray=x if categorical else None,
        fixedrange=x_fixed,
    )
    figure.update_yaxes(fixedrange=y_fixed)

    if x_range is not None:
        figure.update_xaxes(range=list(x_range))

    if y_range is not None:
        figure.update_yaxes(range=list(y_range))

    if quality_bands:
        assert x_range is not None
        low, high = x_range
        for left, right, token in (
            (low, 20, "danger"),
            (20, 28, "warning"),
            (28, high, "success"),
        ):
            figure.add_vrect(
                x0=left,
                x1=right,
                fillcolor=theme.colors[token],
                opacity=0.15,
                line_width=0,
                layer="below",
            )

    description = _description(module, "Bar chart", subject)
    if count:
        description += f"; sum of reported counts: {math.fsum(y)}"

    return (
        figure,
        description,
        _binding(
            pair,
            lambda mode: _bar_trace_updates(mode, module),
            quality_bands=quality_bands,
        ),
    )


def build_per_sequence_quality_scores(
    pair: ThemePair, module: FastqcModule
) -> FigureResult:
    return _bar(
        pair,
        module,
        x_column="Quality",
        y_column="Count",
        subject="per-sequence quality scores",
        categorical=False,
        count=True,
        x_range=(0, max(40, max(_numbers(module, "Quality")))),
        y_fixed=True,
        quality_bands=True,
    )


def build_per_sequence_gc_content(
    pair: ThemePair, module: FastqcModule
) -> FigureResult:
    return _bar(
        pair,
        module,
        x_column="GC Content",
        y_column="Count",
        subject="per-sequence GC content",
        categorical=False,
        count=True,
        y_fixed=True,
    )


def build_per_base_n_content(pair: ThemePair, module: FastqcModule) -> FigureResult:
    return _bar(
        pair,
        module,
        x_column="Base",
        y_column="N-Count",
        subject="per-base N content",
        categorical=True,
        count=False,
    )


def build_sequence_length_distribution(
    pair: ThemePair, module: FastqcModule
) -> FigureResult:
    return _bar(
        pair,
        module,
        x_column="Length",
        y_column="Count",
        subject="sequence length distribution",
        categorical=True,
        count=True,
        y_fixed=True,
    )


def build_sequence_duplication_levels(
    pair: ThemePair, module: FastqcModule
) -> FigureResult:
    go = plotly(subject="FastQC")
    theme = pair.light
    labels = _labels(module, "Duplication Level")
    names = ("Percentage of deduplicated", "Percentage of total")
    figure = go.Figure()
    for index, name in enumerate(names):
        figure.add_trace(
            go.Bar(
                x=labels,
                y=_numbers(module, name),
                name=html.escape(name),
                marker={"color": theme.series[index], "line_width": 0},
            )
        )
    style_figure(figure, theme, "Duplication Level", "Percent")
    figure.update_layout(barmode="group", yaxis=dict(fixedrange=True))
    figure.update_xaxes(type="category", categoryorder="array", categoryarray=labels)
    description = _description(module, "Grouped bar chart", "sequence duplication")
    description += f"; {len(names)} series: {', '.join(names)}"
    return figure, description, _binding(pair, _duplication_trace_updates)


def _heatmap(
    pair: ThemePair,
    module: FastqcModule,
    *,
    bin_column: str,
    names: tuple[str, ...],
    subject: str,
) -> FigureResult:
    go = plotly(subject="FastQC")
    theme = pair.light
    ink = theme.text_on(theme.colors["surface"])
    bins = _labels(module, bin_column)
    series = [html.escape(name) for name in names]
    figure = go.Figure(
        go.Heatmap(
            x=bins,
            y=series,
            z=[_numbers(module, name) for name in names],
            zmin=0,
            zmax=100,
            colorscale=[
                [0, theme.colors["surface"]],
                [1, _status_color(theme, module)],
            ],
            colorbar={
                "title": {
                    "text": "Percent",
                    "font": {"color": ink, "family": theme.font_body},
                },
                "tickfont": {"color": ink, "family": theme.font_body},
                "outlinecolor": theme.colors["border"],
            },
            hovertemplate="Series: %{y}<br>Bin: %{x}<br>Percent: %{z}<extra></extra>",
        )
    )
    style_figure(figure, theme, bin_column, "Series")
    figure.update_xaxes(type="category", categoryorder="array", categoryarray=bins)
    figure.update_yaxes(type="category", categoryorder="array", categoryarray=series)
    description = _description(module, "Percentage heatmap", subject)
    description += f"; {len(names)} series: {', '.join(names)}"
    return (
        figure,
        description,
        _binding(pair, lambda mode: _heatmap_trace_updates(mode, module)),
    )


def build_per_base_sequence_content(
    pair: ThemePair, module: FastqcModule
) -> FigureResult:
    return _heatmap(
        pair,
        module,
        bin_column="Base",
        names=("G", "A", "T", "C"),
        subject="per-base sequence content",
    )


def build_adapter_content(pair: ThemePair, module: FastqcModule) -> FigureResult:
    return _heatmap(
        pair,
        module,
        bin_column="Position",
        names=module.header[1:],
        subject="adapter content",
    )


type FigureBuilder = Callable[[ThemePair, FastqcModule], FigureResult]
