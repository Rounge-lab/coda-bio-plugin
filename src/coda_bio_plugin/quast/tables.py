"""Complete QUAST tables with presentation-only magnitude decoration."""

import html
from collections.abc import Callable
from dataclasses import dataclass

from workflow_coda.context import RenderContext
from workflow_coda.core.table import _controls_bar, _sort_icons_html

from ..shared.numbers import format_table_value
from ..shared.rendering import TablePolicy
from .parser import QuastCell, QuastReport, QuastRow, metric_kind

RowSelector = Callable[[str], bool]
_DEFAULT_TABLE_POLICY = TablePolicy()


@dataclass(frozen=True, slots=True)
class Column:
    """Displayed column and its magnitude scale."""

    label: str
    maximum: int | float | None = None


def selected_rows(report: QuastReport, selector: RowSelector) -> tuple[QuastRow, ...]:
    """Select metrics without changing producer ordering."""
    return tuple(row for row in report.rows if selector(row.key))


def _number(cell: QuastCell) -> int | float | None:
    value = cell.value
    return value if isinstance(value, (int, float)) else None


def _palette_style(context: RenderContext, count: int) -> str:
    declarations: list[str] = []
    for index in range(count):
        light = context.theme.light.series
        dark = context.theme.dark.series
        declarations.extend(
            (
                f"--quast-light-{index}: {light[index % len(light)]}",
                f"--quast-dark-{index}: {dark[index % len(dark)]}",
            )
        )
    return html.escape("; ".join(declarations), quote=True)


def _cell_html(
    cell: QuastCell,
    *,
    maximum: int | float,
    index: int,
    heatmap: bool,
    round_digits: int | None = None,
) -> str:
    number = _number(cell)
    text = (
        format_table_value(cell.text, round_digits) if number is not None else cell.text
    )
    decoration = ""
    if number is not None and maximum > 0:
        fraction = min(1.0, max(0.0, number / maximum))
        style = (
            f"--quast-cell-light: var(--quast-light-{index}); "
            f"--quast-cell-dark: var(--quast-dark-{index}); "
        )
        if heatmap:
            style += f"opacity: {fraction * 0.65:.12g};"
            css_class = "coda-bio-quast__heat"
        else:
            style += f"width: {fraction * 100:.12g}%;"
            css_class = "coda-bio-quast__bar"
        decoration = (
            f'<span class="{css_class}" aria-hidden="true" style="{style}"></span>'
        )
    return (
        '<td class="coda-bio-quast__cell">'
        f'{decoration}<span class="coda-bio-quast__value">'
        f"{html.escape(text)}</span></td>"
    )


def decorated_table_html(
    context: RenderContext,
    columns: tuple[Column, ...],
    rows: tuple[tuple[QuastCell, ...], ...],
    *,
    heatmap: bool = False,
    policy: TablePolicy = _DEFAULT_TABLE_POLICY,
) -> str:
    """Preserve complete plain-text data beneath optional decoration."""
    if any(len(row) != len(columns) for row in rows):
        raise ValueError("QUAST table rows must match the column count")

    headers: list[str] = []
    maxima: list[int | float] = []
    icons = _sort_icons_html(context)
    for index, column in enumerate(columns):
        cells = [row[index] for row in rows]
        numeric = bool(cells) and all(_number(cell) is not None for cell in cells)
        headers.append(
            f'<th scope="col" data-key="{html.escape(column.label, quote=True)}" '
            f'data-type="{"numeric" if numeric else "text"}">'
            f"{html.escape(column.label)}{icons}</th>"
        )
        maxima.append(
            column.maximum
            if column.maximum is not None
            else max(
                (
                    number
                    for cell in cells
                    for number in (_number(cell),)
                    if number is not None
                ),
                default=0,
            )
        )

    body = "".join(
        "<tr>"
        + "".join(
            _cell_html(
                cell,
                maximum=maxima[index],
                index=0 if heatmap else index,
                heatmap=heatmap,
                round_digits=policy.round_digits,
            )
            for index, cell in enumerate(row)
        )
        + "</tr>"
        for row in rows
    )
    limit_attribute = (
        f' data-max-visible-rows="{policy.max_visible_rows}"'
        if policy.max_visible_rows is not None
        else ""
    )
    return (
        '<div class="coda-table coda-bio-quast__table" '
        f'data-copy-rows="{policy.copy_rows}"{limit_attribute} '
        f'style="{_palette_style(context, len(columns))}">'
        f"{_controls_bar(context)}"
        '<div class="coda-table__viewport"><table><thead><tr>'
        f"{''.join(headers)}</tr></thead><tbody>{body}</tbody>"
        "</table></div></div>"
    )


def report_table_html(
    context: RenderContext,
    report: QuastReport,
    rows: tuple[QuastRow, ...],
    *,
    policy: TablePolicy = _DEFAULT_TABLE_POLICY,
) -> str:
    """Transpose metrics and use per-column magnitude scales."""
    columns = (
        Column("Assembly"),
        *(
            Column(
                row.label,
                maximum=100 if metric_kind(row.key) == "percentage" else None,
            )
            for row in rows
        ),
    )
    body = tuple(
        (
            QuastCell(assembly, None),
            *(row.cells[index] for row in rows),
        )
        for index, assembly in enumerate(report.assemblies)
    )
    return decorated_table_html(context, columns, body, policy=policy)


def summary_table_html(
    context: RenderContext,
    report: QuastReport,
    *,
    policy: TablePolicy = _DEFAULT_TABLE_POLICY,
) -> str:
    """Render assemblies by references using one scale across the matrix."""
    maximum: int | float = (
        100
        if report.metric == "genome_fraction"
        else max(
            (
                number
                for row in report.rows
                for cell in row.cells
                for number in (_number(cell),)
                if number is not None
            ),
            default=0,
        )
    )
    columns = (
        Column("Assembly"),
        *(Column(row.label, maximum=maximum) for row in report.rows),
    )
    rows = tuple(
        (
            QuastCell(assembly, None),
            *(row.cells[index] for row in report.rows),
        )
        for index, assembly in enumerate(report.assemblies)
    )
    return decorated_table_html(
        context,
        columns,
        rows,
        heatmap=True,
        policy=policy,
    )
