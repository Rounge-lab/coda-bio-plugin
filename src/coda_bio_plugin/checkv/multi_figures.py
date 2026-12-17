"""Per-sample CheckV percentage charts with explicit denominators."""

import html

from workflow_coda.theme import Theme, ThemePair

from ..shared.figures import (
    FigureResult,
    bind_theme,
    plotly,
    style_figure,
)
from .cohort import SampleReport
from .multi_tables import count_data
from .parser import QUALITY_TOKENS


def build_percentages(
    pair: ThemePair,
    samples: tuple[SampleReport, ...],
    dimension: str,
    *,
    methods: bool,
) -> FigureResult:
    categories, counts = count_data(samples, methods=methods)
    go = plotly(subject="Multi-artifact CheckV")
    figure = go.Figure()

    def color(theme: Theme, index: int, category: str) -> str:
        if not methods:
            return theme.colors[QUALITY_TOKENS[category]]
        return theme.series[index % len(theme.series)]

    plotted = tuple(
        (sample, sample_counts)
        for sample, sample_counts in zip(samples, counts, strict=True)
        if sample.report is not None
        and sample.report.rows
        and sample_counts is not None
    )

    for index, category in enumerate(categories):
        label = "Not available" if methods and category == "NA" else category
        percentages = []
        customdata = []
        labels = []
        for sample, sample_counts in plotted:
            assert sample.report is not None
            total = len(sample.report.rows)
            count = sample_counts[category]
            labels.append(html.escape(sample.address.binding.value))
            percentages.append(count / total * 100)
            customdata.append([count, total])

        figure.add_trace(
            go.Bar(
                x=percentages,
                y=labels,
                orientation="h",
                name=html.escape(label),
                marker={"color": color(pair.light, index, category)},
                customdata=customdata,
                hovertemplate=(
                    "Sample: %{y}<br>"
                    f"{html.escape(label)}<br>"
                    "Sequence count: %{customdata[0]}<br>"
                    "Total sequences: %{customdata[1]}<br>"
                    "Percentage: %{x:.2f}%<extra></extra>"
                ),
            )
        )

    style_figure(
        figure,
        pair.light,
        "Percentage of sequences",
        dimension,
    )
    figure.update_layout(
        barmode="stack",
        bargap=0.08,
        height=150 + 32 * len(plotted),
        margin={"l": 20, "r": 20, "t": 20, "b": 60},
    )
    figure.update_xaxes(
        type="linear",
        range=[0, 100],
    )
    figure.update_yaxes(
        type="category",
        categoryorder="array",
        categoryarray=[
            html.escape(sample.address.binding.value) for sample, _counts in plotted
        ],
        autorange="reversed",
        automargin=True,
    )
    figure.update_yaxes(range=[0, 100])

    return (
        figure,
        "Stacked percentages calculated within each available, non-empty "
        "artifact. Empty artifacts have undefined percentages and are "
        "reported in the count and availability tables.",
        bind_theme(
            pair,
            lambda theme: tuple(
                {"marker.color": color(theme, index, category)}
                for index, category in enumerate(categories)
            ),
        ),
    )
