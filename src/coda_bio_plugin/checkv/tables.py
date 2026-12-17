"""Complete CheckV tables with presentation-only cell bars."""

import html
from collections import Counter
from dataclasses import dataclass
from typing import Final

from workflow_coda.context import RenderContext
from workflow_coda.core.table import _controls_bar, _sort_icons_html

from ..shared.numbers import format_table_value
from ..shared.rendering import TablePolicy
from .parser import (
    NUMERIC_COLUMNS,
    QUALITY_ORDER,
    QUALITY_TOKENS,
    CheckvCell,
    CheckvReport,
)

_DEFAULT_POLICY: Final[TablePolicy] = TablePolicy()


@dataclass(frozen=True, slots=True)
class Column:
    """Column bar policy and optional quality presentation token."""

    label: str
    bars: bool = False
    maximum: int | float | None = None
    token: str | None = None
    series_index: int | None = None


def _palette_style(context: RenderContext, columns: tuple[Column, ...]) -> str:
    declarations: list[str] = []
    for index, column in enumerate(columns):
        series_index = column.series_index if column.series_index is not None else index
        light = context.theme.light
        dark = context.theme.dark
        light_color = (
            light.colors[column.token]
            if column.token is not None
            else light.series[series_index % len(light.series)]
        )
        dark_color = (
            dark.colors[column.token]
            if column.token is not None
            else dark.series[series_index % len(dark.series)]
        )
        declarations.extend(
            (
                f"--checkv-light-{index}: {light_color}",
                f"--checkv-dark-{index}: {dark_color}",
            )
        )
    return html.escape("; ".join(declarations), quote=True)


def _cell_html(
    cell: CheckvCell,
    *,
    index: int,
    maximum: int | float,
    bars: bool,
    policy: TablePolicy,
) -> str:
    text = (
        format_table_value(cell.text, policy.round_digits)
        if cell.number is not None
        else cell.text
    )
    decoration = ""
    if bars and cell.number is not None and maximum > 0:
        fraction = min(1.0, max(0.0, cell.number / maximum))
        decoration = (
            '<span class="coda-bio-checkv__bar" aria-hidden="true" '
            f'style="width: {fraction * 100:.12g}%; '
            f"--checkv-cell-light: var(--checkv-light-{index}); "
            f'--checkv-cell-dark: var(--checkv-dark-{index});"></span>'
        )
    return (
        '<td class="coda-bio-checkv__cell">'
        f'{decoration}<span class="coda-bio-checkv__value">'
        f"{html.escape(text)}</span></td>"
    )


def decorated_table_html(
    context: RenderContext,
    columns: tuple[Column, ...],
    rows: tuple[tuple[CheckvCell, ...], ...],
    *,
    policy: TablePolicy = _DEFAULT_POLICY,
    row_maxima: tuple[int | float, ...] | None = None,
) -> str:
    """Render all cells using core controls and conservative sorting types."""
    if any(len(row) != len(columns) for row in rows):
        raise ValueError("CheckV table rows must match the column count")
    if row_maxima is not None and len(row_maxima) != len(rows):
        raise ValueError("CheckV row scales must match the row count")

    icons = _sort_icons_html(context)
    headers = []
    maxima: list[int | float] = []
    for index, column in enumerate(columns):
        cells = [row[index] for row in rows]
        numeric = bool(cells) and all(cell.number is not None for cell in cells)
        style = (
            f' style="--checkv-cell-light: var(--checkv-light-{index}); '
            f'--checkv-cell-dark: var(--checkv-dark-{index});"'
            if column.token is not None
            else ""
        )
        css_class = (
            ' class="coda-bio-checkv__quality-header"'
            if column.token is not None
            else ""
        )
        headers.append(
            f'<th scope="col" data-key="{html.escape(column.label, quote=True)}" '
            f'data-type="{"numeric" if numeric else "text"}"{css_class}{style}>'
            f"{html.escape(column.label)}{icons}</th>"
        )
        maxima.append(
            column.maximum
            if column.maximum is not None
            else max(
                (cell.number for cell in cells if cell.number is not None),
                default=0,
            )
        )

    body = "".join(
        "<tr>"
        + "".join(
            _cell_html(
                cell,
                index=index,
                maximum=(
                    row_maxima[row_index] if row_maxima is not None else maxima[index]
                ),
                bars=columns[index].bars,
                policy=policy,
            )
            for index, cell in enumerate(row)
        )
        + "</tr>"
        for row_index, row in enumerate(rows)
    )
    limit = (
        f' data-max-visible-rows="{policy.max_visible_rows}"'
        if policy.max_visible_rows is not None
        else ""
    )
    return (
        '<div class="coda-table coda-bio-checkv__table" '
        f'data-copy-rows="{policy.copy_rows}"{limit} '
        f'style="{_palette_style(context, columns)}">'
        f"{_controls_bar(context)}"
        '<div class="coda-table__viewport"><table><thead><tr>'
        f"{''.join(headers)}</tr></thead><tbody>{body}</tbody>"
        "</table></div></div>"
    )


def quality_table_html(
    context: RenderContext,
    report: CheckvReport,
    policy: TablePolicy,
) -> str:
    """Transpose quality categories with shared count and percentage scales."""
    counts = Counter(report.cell(row, "checkv_quality").text for row in report.rows)
    total = len(report.rows)
    columns = (
        Column("Metric"),
        *(
            Column(quality, bars=True, token=QUALITY_TOKENS[quality])
            for quality in QUALITY_ORDER
        ),
    )
    rows = (
        (
            CheckvCell("Sequence count"),
            *(CheckvCell(str(counts[q]), counts[q]) for q in QUALITY_ORDER),
        ),
        (
            CheckvCell("Percentage of sequences"),
            *(
                CheckvCell(str(counts[q] / total * 100), counts[q] / total * 100)
                if total
                else CheckvCell("NA")
                for q in QUALITY_ORDER
            ),
        ),
    )
    return decorated_table_html(
        context,
        columns,
        rows,
        policy=policy,
        row_maxima=(max(counts.values(), default=0), 100),
    )


def methods_table_html(
    context: RenderContext,
    report: CheckvReport,
    policy: TablePolicy,
) -> str:
    """Aggregate literal method labels; missing methods form a separate row."""
    counts = Counter(
        report.cell(row, "completeness_method").text for row in report.rows
    )
    methods = sorted(method for method in counts if method != "NA")
    if counts["NA"]:
        methods.append("NA")
    total = len(report.rows)
    rows = tuple(
        (
            CheckvCell("Not available" if method == "NA" else method),
            CheckvCell(str(counts[method]), counts[method]),
            CheckvCell(
                str(counts[method] / total * 100),
                counts[method] / total * 100,
            ),
        )
        for method in methods
    )
    return decorated_table_html(
        context,
        (
            Column("Reported completeness method"),
            Column("Sequence count", bars=True),
            Column("Percentage of sequences", bars=True, maximum=100),
        ),
        rows,
        policy=policy,
    )


def source_table_html(
    context: RenderContext,
    report: CheckvReport,
    policy: TablePolicy,
) -> str:
    """Preserve source row order, columns, text, and missing values."""
    columns = tuple(
        Column(
            column,
            bars=column in NUMERIC_COLUMNS,
            maximum=100 if column in {"completeness", "contamination"} else None,
        )
        for column in report.header
    )
    return decorated_table_html(
        context,
        columns,
        tuple(row.cells for row in report.rows),
        policy=policy,
    )
