"""Plotly figures using validated CheckV observations and supplied judgments."""

import html
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from .cohort import FigureData

from workflow_coda.theme import Theme, ThemePair

from ..shared.figures import (
    FigureResult,
    TraceUpdates,
    bind_theme,
    plotly,
    style_figure,
)
from .parser import QUALITY_ORDER, QUALITY_TOKENS, CheckvRow

type GroupBy = Literal["none", "provirus"]
type PlotKind = Literal["box", "violin"]
type LengthField = Literal["contig_length", "proviral_length"]


def _text(report: FigureData, row: CheckvRow, column: str) -> str:
    return html.escape(report.cell(row, column).text)


def _hover_data(
    report: FigureData,
    row: CheckvRow,
    sample_labels: dict[int, str] | None = None,
) -> list[str]:
    values = [
        _text(report, row, column)
        for column in (
            "contig_id",
            "contig_length",
            "proviral_length",
            "checkv_quality",
            "provirus",
            "completeness_method",
            "completeness",
            "contamination",
            "warnings",
        )
    ]
    if sample_labels is not None:
        values.append(html.escape(sample_labels[id(row)]))
    return values


_HOVER = (
    "Contig: %{customdata[0]}<br>"
    "Contig length (bp): %{customdata[1]}<br>"
    "Proviral length (bp): %{customdata[2]}<br>"
    "CheckV quality: %{customdata[3]}<br>"
    "Reported provirus: %{customdata[4]}<br>"
    "Completeness method: %{customdata[5]}<br>"
    "Completeness (%): %{customdata[6]}<br>"
    "Contamination (%): %{customdata[7]}<br>"
    "Warnings: %{customdata[8]}<extra></extra>"
)
_SAMPLE_HOVER = "Sample: %{customdata[9]}<br>" + _HOVER


def _distribution_updates(
    theme: Theme, styles: tuple[tuple[str | None, int], ...]
) -> TraceUpdates:
    return tuple(
        {
            "marker.color": (
                theme.colors[token]
                if token is not None
                else theme.series[index % len(theme.series)]
            ),
            "line.color": (
                theme.colors[token]
                if token is not None
                else theme.series[index % len(theme.series)]
            ),
        }
        for token, index in styles
    )


def build_length_by_quality(
    pair: ThemePair,
    report: FigureData,
    *,
    kind: PlotKind,
    group_by: GroupBy,
    length_field: LengthField,
    sample_labels: dict[int, str] | None = None,
) -> FigureResult:
    """Build distributions without dropping outliers or inventing groups."""
    go = plotly(subject="CheckV")
    figure = go.Figure()
    styles: list[tuple[str | None, int]] = []
    groups = ("Yes", "No") if group_by == "provirus" else ("none",)

    for group_index, group in enumerate(groups):
        for quality in QUALITY_ORDER:
            rows = tuple(
                row
                for row in report.rows
                if report.cell(row, "checkv_quality").text == quality
                and report.cell(row, length_field).number is not None
                and (group == "none" or report.cell(row, "provirus").text == group)
            )
            if not rows:
                continue
            token = QUALITY_TOKENS[quality] if group == "none" else None
            color = (
                pair.light.colors[token]
                if token is not None
                else pair.light.series[group_index % len(pair.light.series)]
            )
            lengths = []
            for row in rows:
                number = report.cell(row, length_field).number
                assert number is not None
                lengths.append(number / 1000)

            name = quality if group == "none" else f"Reported provirus: {group}"
            common = {
                "x": lengths,
                "y": [quality] * len(rows),
                "orientation": "h",
                "name": name,
                "legendgroup": name,
                "offsetgroup": group,
                "showlegend": not any(trace.name == name for trace in figure.data),
                "marker": {"color": color, "size": 4},
                "line": {"color": color},
                "customdata": [_hover_data(report, row, sample_labels) for row in rows],
                "hovertemplate": (
                    _SAMPLE_HOVER if sample_labels is not None else _HOVER
                ),
            }
            if kind == "box":
                figure.add_trace(
                    go.Box(
                        **common,
                        boxpoints="all",
                        jitter=0.25,
                        pointpos=0,
                        quartilemethod="linear",
                    )
                )
            else:
                figure.add_trace(
                    go.Violin(
                        **common,
                        points="all",
                        jitter=0.25,
                        pointpos=0,
                        spanmode="hard",
                        box={"visible": True},
                        scalemode="width",
                    )
                )
            styles.append((token, group_index))

    title = (
        "Contig length (kbp)"
        if length_field == "contig_length"
        else "Proviral length (kbp)"
    )
    style_figure(figure, pair.light, title, "Reported CheckV quality")
    figure.update_layout(
        boxmode="group",
        violinmode="group",
        legend={"groupclick": "togglegroup"},
    )
    figure.update_xaxes(type="linear", rangemode="tozero")
    figure.update_yaxes(
        type="category",
        categoryorder="array",
        categoryarray=list(QUALITY_ORDER),
        autorange="reversed",
    )

    counts = []
    for group in groups:
        for quality in QUALITY_ORDER:
            count = sum(
                report.cell(row, "checkv_quality").text == quality
                and report.cell(row, length_field).number is not None
                and (group == "none" or report.cell(row, "provirus").text == group)
                for row in report.rows
            )
            label = quality if group == "none" else f"{quality}, provirus {group}"
            counts.append(f"{label}: n={count}")

    description = (
        f"CheckV {kind} plot of {title.lower()} by reported quality. "
        + "; ".join(counts)
        + ". All included observations contribute to the distributions."
    )
    return (
        figure,
        description,
        bind_theme(
            pair,
            lambda theme: _distribution_updates(theme, tuple(styles)),
        ),
    )


def build_completeness_contamination(
    pair: ThemePair,
    report: FigureData,
    *,
    group_by: GroupBy,
    sample_labels: dict[int, str] | None = None,
) -> FigureResult:
    """Color by quality and optionally distinguish provirus marker symbols."""
    go = plotly(subject="CheckV")
    figure = go.Figure()
    tokens: list[str] = []
    groups = ("Yes", "No") if group_by == "provirus" else ("none",)

    for quality in QUALITY_ORDER:
        for group in groups:
            rows = tuple(
                row
                for row in report.rows
                if report.cell(row, "checkv_quality").text == quality
                and report.cell(row, "completeness").number is not None
                and report.cell(row, "contamination").number is not None
                and (group == "none" or report.cell(row, "provirus").text == group)
            )
            if not rows:
                continue
            token = QUALITY_TOKENS[quality]
            name = (
                quality
                if group == "none"
                else f"{quality} — Reported provirus: {group}"
            )
            figure.add_trace(
                go.Scatter(
                    x=[report.cell(row, "completeness").number for row in rows],
                    y=[report.cell(row, "contamination").number for row in rows],
                    mode="markers",
                    name=name,
                    marker={
                        "color": pair.light.colors[token],
                        "symbol": "diamond" if group == "Yes" else "circle",
                        "size": 7,
                        "opacity": 0.8,
                    },
                    customdata=[
                        _hover_data(report, row, sample_labels) for row in rows
                    ],
                    hovertemplate=(
                        _SAMPLE_HOVER if sample_labels is not None else _HOVER
                    ),
                )
            )
            tokens.append(token)

    style_figure(
        figure,
        pair.light,
        "Reported completeness (%)",
        "Reported contamination (%)",
    )
    figure.update_xaxes(type="linear", rangemode="tozero")
    figure.update_yaxes(type="linear", rangemode="tozero")
    return (
        figure,
        "Scatter plot of reported CheckV completeness versus contamination; "
        "colors represent reported CheckV quality"
        + (
            "; diamond markers indicate reported provirus Yes and "
            "circle markers indicate No."
            if group_by == "provirus"
            else "; all observations use the same marker symbol."
        ),
        bind_theme(
            pair,
            lambda theme: tuple(
                {"marker.color": theme.colors[token]} for token in tokens
            ),
        ),
    )
