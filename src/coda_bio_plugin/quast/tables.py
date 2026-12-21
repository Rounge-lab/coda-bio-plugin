"""Complete QUAST tables using core's public magnitude renderer."""

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

from workflow_coda.context import RenderContext
from workflow_coda.core.table_decoration import TableDecoration
from workflow_coda.core.table_parameters import TableValuePolicy
from workflow_coda.core.table_rendering import (
    TableColumn,
    table_html,
)
from workflow_coda.core.table_rendering import (
    TablePolicy as CoreTablePolicy,
)

from ..shared.rendering import TablePolicy
from .parser import QuastCell, QuastReport, QuastRow, metric_kind

RowSelector = Callable[[str], bool]
_DEFAULT_TABLE_POLICY = TablePolicy()


@dataclass(frozen=True, slots=True)
class Column:
    """Displayed column and its optional fixed magnitude scale."""

    label: str
    maximum: int | float | None = None
    force_text: bool = False


def selected_rows(report: QuastReport, selector: RowSelector) -> tuple[QuastRow, ...]:
    """Select metrics without changing producer ordering."""
    return tuple(row for row in report.rows if selector(row.key))


def _number(cell: QuastCell) -> int | float | None:
    value = cell.value
    return value if isinstance(value, (int, float)) else None


def decorated_table_html(
    context: RenderContext,
    columns: tuple[Column, ...],
    rows: tuple[tuple[QuastCell, ...], ...],
    *,
    heatmap: bool = False,
    policy: TablePolicy = _DEFAULT_TABLE_POLICY,
) -> str:
    """Delegate complete source text and presentation policy to core."""
    if any(len(row) != len(columns) for row in rows):
        raise ValueError("QUAST table rows must match the column count")

    maxima: list[tuple[str, Decimal]] = []
    for index, column in enumerate(columns):
        cells = tuple(row[index] for row in rows)
        numeric = (
            not column.force_text
            and any(_number(cell) is not None for cell in cells)
            and all(_number(cell) is not None or cell.unavailable for cell in cells)
        )

        # Core accepts maxima only for eligible decorated columns.
        # All-unavailable columns have no numeric evidence.
        if numeric and column.maximum is not None:
            maxima.append((column.label, Decimal(str(column.maximum))))

    return table_html(
        context,
        tuple(
            TableColumn(column.label, force_text=column.force_text)
            for column in columns
        ),
        tuple(tuple(cell.text for cell in row) for row in rows),
        policy=CoreTablePolicy(
            values=TableValuePolicy(
                round_digits=policy.round_digits,
                na_values=("-",),
                keep_default_na=False,
            ),
            max_visible_rows=policy.max_visible_rows,
            copy_rows=policy.copy_rows,
            decoration=TableDecoration(
                kind="heatmap" if heatmap else "bar",
                scale="table" if heatmap else "column",
                column_maxima=tuple(maxima),
                color="series-1" if heatmap else "series",
            ),
        ),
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
        Column("Assembly", force_text=True),
        *(
            Column(
                row.label,
                maximum=100 if metric_kind(row.key) == "percentage" else None,
                force_text=metric_kind(row.key) in (None, "unaligned"),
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
    maximum = 100 if report.metric == "genome_fraction" else None
    columns = (
        Column("Assembly", force_text=True),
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
