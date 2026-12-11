"""Comparison figures for multiple parsed FastQC reports.

Values remain producer-supplied: no interpolation, rebinning, normalization,
or missing-to-zero conversion. Theme bindings update presentation only.
"""

import html
import re
from collections.abc import Callable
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
from .multi_rendering import SampleModule
from .parser import FastqcModule
from .rendering import STATUS_PRESENTATION

_BIN = re.compile(r"([0-9]+)(?:-([0-9]+))?")


def _available(
    samples: tuple[SampleModule, ...],
) -> tuple[SampleModule, ...]:
    """Select non-empty modules; callers render missing/empty notices."""
    return tuple(
        sample for sample in samples if sample.module is not None and sample.module.rows
    )


def _values(module: FastqcModule, column: str) -> list[str]:
    index = module.header.index(column)
    return [row[index] for row in module.rows]


def _numbers(module: FastqcModule, column: str) -> list[float]:
    return [float(value) for value in _values(module, column)]


def _label(sample: SampleModule) -> str:
    return html.escape(sample.sample.address.binding.value)


def _status(sample: SampleModule) -> str:
    assert sample.module is not None
    return STATUS_PRESENTATION[sample.module.status][2]


def _status_color(theme: Theme, sample: SampleModule) -> str:
    assert sample.module is not None
    return theme.colors[STATUS_PRESENTATION[sample.module.status][1]]


def _series_color(theme: Theme, index: int) -> str:
    return theme.series[index % len(theme.series)]


def _bins(
    samples: tuple[SampleModule, ...],
    column: str,
) -> tuple[str, ...]:
    """Union exact labels, naturally ordering integer/range bins.

    Other categorical vocabularies, including duplication levels, retain
    their first-seen order.
    """
    labels = tuple(
        dict.fromkeys(
            value
            for sample in samples
            if sample.module is not None
            for value in _values(sample.module, column)
        )
    )
    if not all(_BIN.fullmatch(label) is not None for label in labels):
        return labels

    def key(label: str) -> tuple[int, int]:
        match = _BIN.fullmatch(label)
        assert match is not None
        start = int(match.group(1))
        end = int(match.group(2)) if match.group(2) else start
        return start, end

    return tuple(sorted(labels, key=key))


def _aligned(
    module: FastqcModule,
    bin_column: str,
    value_column: str,
    bins: tuple[str, ...],
) -> list[float | None]:
    """Align exact labels; absent bins remain gaps."""
    labels = _values(module, bin_column)
    if len(set(labels)) != len(labels):
        raise ValueError(
            f"Multi-FastQC: module {module.name!r} contains duplicate "
            f"{bin_column!r} labels; exact-bin comparison is ambiguous"
        )
    values = dict(zip(labels, _numbers(module, value_column), strict=True))
    return [values.get(label) for label in bins]


def _line_updates(
    theme: Theme,
    samples: tuple[SampleModule, ...],
) -> TraceUpdates:
    return tuple(
        {
            "line.color": _status_color(theme, sample),
            "marker.color": _status_color(theme, sample),
        }
        for sample in samples
    )


def _quality_guides(theme: Theme) -> dict[str, JsonValue]:
    return {
        f"shapes[{index}].fillcolor": theme.colors[token]
        for index, token in enumerate(("danger", "warning", "success"))
    }


def _description(
    samples: tuple[SampleModule, ...],
    subject: str,
) -> str:
    return (
        f"Multi-sample {subject}; {len(samples)} samples with supplied rows. "
        "Missing bins are not interpreted as zero. "
        "Statuses are FastQC's reported module decisions."
    )


def _line(
    pair: ThemePair,
    supplied: tuple[SampleModule, ...],
    *,
    x_column: str,
    y_column: str,
    subject: str,
    categorical: bool,
    quality_guides: bool = False,
) -> FigureResult:
    samples = _available(supplied)
    if not samples:
        raise ValueError("Multi-FastQC line figures require non-empty modules")

    go = plotly(subject="Multi-FastQC")
    figure = go.Figure()
    bins = _bins(samples, x_column) if categorical else ()
    seen_statuses: set[str] = set()
    all_y: list[float] = []

    for sample in samples:
        module = sample.module
        assert module is not None
        all_y.extend(_numbers(module, y_column))
        if categorical:
            x: list[str] | list[float] = [html.escape(label) for label in bins]
            y = _aligned(module, x_column, y_column, bins)
        else:
            coordinates = sorted(
                zip(
                    _numbers(module, x_column),
                    _numbers(module, y_column),
                    strict=True,
                )
            )
            x = [coordinate for coordinate, _value in coordinates]
            y = [value for _coordinate, value in coordinates]

        group_title = (
            {"text": _status(sample)} if module.status not in seen_statuses else None
        )
        seen_statuses.add(module.status)
        figure.add_trace(
            go.Scatter(
                x=x,
                y=y,
                name=_label(sample),
                legendgroup=module.status,
                legendgrouptitle=group_title,
                mode="lines+markers",
                connectgaps=False,
                line={"color": _status_color(pair.light, sample)},
                marker={"color": _status_color(pair.light, sample), "size": 4},
                hovertemplate=(
                    f"Sample: {_label(sample)}<br>"
                    f"Status: {_status(sample)}<br>"
                    f"{html.escape(x_column)}: %{{x}}<br>"
                    f"{html.escape(y_column)}: %{{y}}"
                    "<extra></extra>"
                ),
            )
        )

    style_figure(figure, pair.light, x_column, y_column)
    figure.update_layout(
        legend={"groupclick": "toggleitem", "traceorder": "grouped"},
    )
    if categorical:
        figure.update_xaxes(
            type="category",
            categoryorder="array",
            categoryarray=[html.escape(label) for label in bins],
        )
    else:
        figure.update_xaxes(type="linear")

    extra_layout = None
    if quality_guides:
        low = min(0.0, min(all_y))
        high = max(40.0, max(all_y))
        padding = max((high - low) * 0.05, 1.0)
        low = low - padding if low < 0 else low
        high = high + padding if high > 40 else high
        for bottom, top, token in (
            (low, 20, "danger"),
            (20, 28, "warning"),
            (28, high, "success"),
        ):
            figure.add_hrect(
                y0=bottom,
                y1=top,
                fillcolor=pair.light.colors[token],
                opacity=0.15,
                line_width=0,
                layer="below",
            )
        figure.update_yaxes(range=[low, high])
        extra_layout = _quality_guides
    elif x_column == "Quality":
        maximum = max(
            max(_numbers(sample.module, x_column))
            for sample in samples
            if sample.module is not None
        )
        high = max(40, maximum)
        figure.update_xaxes(range=[0, high])

        for left, right, token in (
            (0, 20, "danger"),
            (20, 28, "warning"),
            (28, high, "success"),
        ):
            figure.add_vrect(
                x0=left,
                x1=right,
                fillcolor=pair.light.colors[token],
                opacity=0.15,
                line_width=0,
                layer="below",
            )

        extra_layout = _quality_guides

    return (
        figure,
        _description(samples, subject),
        bind_theme(
            pair,
            lambda theme: _line_updates(theme, samples),
            extra_layout=extra_layout,
        ),
    )


def build_per_base_sequence_quality(
    pair: ThemePair,
    samples: tuple[SampleModule, ...],
) -> FigureResult:
    """Compare reported means, not reconstructed quality distributions."""
    return _line(
        pair,
        samples,
        x_column="Base",
        y_column="Mean",
        subject="reported mean per-base sequence quality",
        categorical=True,
        quality_guides=True,
    )


def build_per_sequence_quality_scores(
    pair: ThemePair,
    samples: tuple[SampleModule, ...],
) -> FigureResult:
    return _line(
        pair,
        samples,
        x_column="Quality",
        y_column="Count",
        subject="per-sequence quality counts",
        categorical=False,
    )


def build_per_sequence_gc_content(
    pair: ThemePair,
    samples: tuple[SampleModule, ...],
) -> FigureResult:
    return _line(
        pair,
        samples,
        x_column="GC Content",
        y_column="Count",
        subject="per-sequence GC counts",
        categorical=False,
    )


def build_sequence_length_distribution(
    pair: ThemePair,
    samples: tuple[SampleModule, ...],
) -> FigureResult:
    return _line(
        pair,
        samples,
        x_column="Length",
        y_column="Count",
        subject="sequence length counts",
        categorical=True,
    )


def _heatmap_updates(
    theme: Theme,
    count: int,
) -> TraceUpdates:
    """Match each numeric heatmap followed by its status indicator."""
    ink = theme.text_on(theme.colors["surface"])
    updates: list[dict[str, JsonValue]] = []
    for index in range(count):
        updates.append(
            {
                "colorscale": [
                    [0, theme.colors["surface"]],
                    [1, _series_color(theme, index)],
                ],
                "colorbar.tickfont.color": ink,
                "colorbar.tickfont.family": theme.font_body,
                "colorbar.title.font.color": ink,
                "colorbar.title.font.family": theme.font_body,
                "colorbar.outlinecolor": theme.colors["border"],
            }
        )
        updates.append(
            {
                "colorscale": [
                    [0, theme.colors["success"]],
                    [0.5, theme.colors["warning"]],
                    [1, theme.colors["danger"]],
                ],
            }
        )
    return tuple(updates)


def _subplot_updates(theme: Theme, count: int) -> dict[str, JsonValue]:
    """Theme every subplot without changing ranges or reader state."""
    updates: dict[str, JsonValue] = {}
    for index in range(1, count * 2 + 1):
        suffix = "" if index == 1 else str(index)
        for axis in ("xaxis", "yaxis"):
            for property_name in ("gridcolor", "linecolor", "zerolinecolor"):
                updates[f"{axis}{suffix}.{property_name}"] = theme.colors["border"]

    ink = theme.text_on(theme.colors["surface"])
    for index in range(count * 2):
        updates[f"annotations[{index}].font.color"] = ink
        updates[f"annotations[{index}].font.family"] = theme.font_body
    return updates


def _heatmaps(
    pair: ThemePair,
    supplied: tuple[SampleModule, ...],
    *,
    bin_column: str,
    columns: tuple[str, ...],
    subject: str,
) -> FigureResult:
    samples = _available(supplied)
    if not samples or not columns:
        raise ValueError("Multi-FastQC heatmaps require non-empty modules and series")

    go = plotly(subject="Multi-FastQC")
    count = len(columns)
    panel_height = max(220, len(samples) * 22)
    panel_gap = 90
    plot_height = count * panel_height + (count - 1) * panel_gap
    # Imported only after the lazy Plotly gate above.
    from plotly.subplots import make_subplots

    figure: Any = make_subplots(
        rows=len(columns),
        cols=2,
        column_widths=[0.94, 0.06],
        horizontal_spacing=0.02,
        vertical_spacing=panel_gap / plot_height if count > 1 else 0,
        subplot_titles=tuple(
            title for column in columns for title in (html.escape(column), "Status")
        ),
    )
    bins = _bins(samples, bin_column)
    labels = [_label(sample) for sample in samples]
    status_codes = {"pass": 0, "warn": 1, "fail": 2}

    for index, column in enumerate(columns):
        z: list[list[float | None]] = []
        customdata: list[list[str]] = []
        for sample in samples:
            module = sample.module
            assert module is not None
            values: list[float | None]
            if column in module.header:
                values = _aligned(module, bin_column, column, bins)
            else:
                values = [None] * len(bins)
            z.append(values)
            customdata.append([_status(sample)] * len(bins))

        figure.add_trace(
            go.Heatmap(
                x=[html.escape(label) for label in bins],
                y=labels,
                z=z,
                customdata=customdata,
                zmin=0,
                zmax=100,
                colorscale=[
                    [0, pair.light.colors["surface"]],
                    [1, _series_color(pair.light, index)],
                ],
                colorbar={
                    "title": {"text": "Percent"},
                    "len": 0.75 / len(columns),
                    "y": 1 - (index + 0.5) / len(columns),
                },
                hoverongaps=False,
                hovertemplate=(
                    "Sample: %{y}<br>"
                    f"{html.escape(bin_column)}: %{{x}}<br>"
                    f"{html.escape(column)}: %{{z}}%<br>"
                    "Status: %{customdata}<extra></extra>"
                ),
            ),
            row=index + 1,
            col=1,
        )
        figure.add_trace(
            go.Heatmap(
                x=["Status"],
                y=labels,
                z=[
                    [status_codes[sample.module.status]]
                    for sample in samples
                    if sample.module is not None
                ],
                customdata=[[_status(sample)] for sample in samples],
                zmin=0,
                zmax=2,
                colorscale=[
                    [0, pair.light.colors["success"]],
                    [0.5, pair.light.colors["warning"]],
                    [1, pair.light.colors["danger"]],
                ],
                showscale=False,
                hovertemplate=("Sample: %{y}<br>Status: %{customdata}<extra></extra>"),
            ),
            row=index + 1,
            col=2,
        )
        figure.update_xaxes(
            type="category",
            categoryorder="array",
            categoryarray=[html.escape(label) for label in bins],
            title_text=None,
            automargin=True,
            row=index + 1,
            col=1,
        )
        figure.update_xaxes(
            showticklabels=False,
            row=index + 1,
            col=2,
        )
        for col in (1, 2):
            figure.update_yaxes(
                type="category",
                categoryorder="array",
                categoryarray=labels,
                autorange="reversed",
                showticklabels=col == 1,
                row=index + 1,
                col=col,
            )

    style_figure(figure, pair.light, bin_column, "Sample")

    # style_figure may set the first axis title; clear every x-axis title
    # before placing the shared title below the final numeric panel.
    figure.update_xaxes(title_text=None)
    figure.update_xaxes(
        title_text=html.escape(bin_column),
        title_standoff=16,
        row=count,
        col=1,
    )
    figure.update_yaxes(automargin=True)

    figure.update_layout(
        height=plot_height + 150,
        margin={"t": 65, "b": 85},
    )

    # Reserve a small pixel-based offset above each panel for its title.
    for index in range(count):
        suffix = "" if index == 0 else str(index * 2 + 1)
        domain = figure.layout[f"yaxis{suffix}"].domain
        bottom, top = domain
        for annotation in figure.layout.annotations[index * 2 : index * 2 + 2]:
            annotation.update(
                y=top + 12 / plot_height,
                yanchor="bottom",
                font={"size": 14},
            )

        figure.data[index * 2].update(
            colorbar={
                "len": (top - bottom) * 0.85,
                "y": (top + bottom) / 2,
            }
        )
    binding = bind_theme(
        pair,
        lambda theme: _heatmap_updates(theme, len(columns)),
        extra_layout=lambda theme: _subplot_updates(theme, len(columns)),
    )
    # Apply the full light binding, including secondary subplot axes.
    figure.update_layout(binding.light.layout)
    for trace, updates in zip(figure.data, binding.light.traces, strict=True):
        trace.update(updates)

    return figure, _description(samples, subject), binding


def build_per_base_sequence_content(
    pair: ThemePair,
    samples: tuple[SampleModule, ...],
) -> FigureResult:
    return _heatmaps(
        pair,
        samples,
        bin_column="Base",
        columns=("G", "A", "T", "C"),
        subject="per-base nucleotide percentages",
    )


def build_per_base_n_content(
    pair: ThemePair,
    samples: tuple[SampleModule, ...],
) -> FigureResult:
    return _heatmaps(
        pair,
        samples,
        bin_column="Base",
        columns=("N-Count",),
        subject="per-base N percentages",
    )


def build_sequence_duplication_levels(
    pair: ThemePair,
    samples: tuple[SampleModule, ...],
) -> FigureResult:
    return _heatmaps(
        pair,
        samples,
        bin_column="Duplication Level",
        columns=("Percentage of total", "Percentage of deduplicated"),
        subject="sequence duplication percentages",
    )


def build_adapter_content(
    pair: ThemePair,
    samples: tuple[SampleModule, ...],
) -> FigureResult:
    columns = tuple(
        dict.fromkeys(
            column
            for sample in _available(samples)
            if sample.module is not None
            for column in sample.module.header[1:]
        )
    )
    return _heatmaps(
        pair,
        samples,
        bin_column="Position",
        columns=columns,
        subject="adapter percentages",
    )


type MultiFigureBuilder = Callable[
    [ThemePair, tuple[SampleModule, ...]],
    FigureResult,
]
