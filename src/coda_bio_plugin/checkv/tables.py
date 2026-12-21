"""Complete CheckV tables using core's public magnitude renderer."""

from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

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
from workflow_coda.core.table_values import column_type, infer_value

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
    """Numeric decoration policy and optional quality presentation token.

    Columns without bars remain literal text, including identifiers,
    method labels, and unknown source metadata.
    """

    label: str
    bars: bool = False
    maximum: int | float | None = None
    token: str | None = None
    series_index: int | None = None


def _column_color(column: Column, index: int, palette_length: int) -> str:
    """Resolve a specific token or palette reference for one column."""
    token = column.token
    if token is not None:
        return token

    series_index = column.series_index
    if series_index is None:
        series_index = index
    return f"series-{series_index % palette_length + 1}"


def decorated_table_html(
    context: RenderContext,
    columns: tuple[Column, ...],
    rows: tuple[tuple[CheckvCell, ...], ...],
    *,
    policy: TablePolicy = _DEFAULT_POLICY,
    row_maxima: tuple[int | float, ...] | None = None,
) -> str:
    """Delegate source text, exact sorting, and magnitude styles to core."""
    if any(len(row) != len(columns) for row in rows):
        raise ValueError("CheckV table rows must match the column count")
    if row_maxima is not None and len(row_maxima) != len(rows):
        raise ValueError("CheckV row scales must match the row count")

    values_policy = TableValuePolicy(
        round_digits=policy.round_digits,
        na_values=("NA", "Column not supplied"),
        keep_default_na=False,
    )

    # Match core eligibility before supplying explicit decoration references.
    # All-missing columns have no numeric evidence and receive no overrides.
    selected = tuple(
        index
        for index, column in enumerate(columns)
        if column.bars
        and column_type(
            tuple(
                infer_value(row[index].text, na_tokens=values_policy.na_tokens)
                for row in rows
            )
        )
        == "numeric"
    )

    palette_length = len(context.theme.light.series)
    colors: tuple[tuple[str, str], ...] = tuple(
        (
            columns[index].label,
            _column_color(columns[index], index, palette_length),
        )
        for index in selected
    )

    maxima = tuple(
        (columns[index].label, Decimal(str(columns[index].maximum)))
        for index in selected
        if columns[index].maximum is not None
    )

    explicit_rows: tuple[tuple[int, Decimal], ...] = ()
    if row_maxima is not None:
        if maxima:
            raise ValueError("CheckV row and column scales cannot be combined")

        overrides: list[tuple[int, Decimal]] = []
        for index, value in enumerate(row_maxima):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(
                    "CheckV row scales must be non-negative, finite numbers"
                )
            maximum = Decimal(str(value))
            if not maximum.is_finite() or maximum < 0:
                raise ValueError(
                    "CheckV row scales must be non-negative, finite numbers"
                )
            # The empty overview's count row has an automatic zero maximum.
            # Core's explicit maxima must be strictly positive.
            if maximum > 0:
                overrides.append((index, maximum))
        explicit_rows = tuple(overrides)

    return table_html(
        context,
        tuple(
            TableColumn(column.label, force_text=not column.bars) for column in columns
        ),
        tuple(tuple(cell.text for cell in row) for row in rows),
        policy=CoreTablePolicy(
            values=values_policy,
            max_visible_rows=policy.max_visible_rows,
            copy_rows=policy.copy_rows,
            decoration=TableDecoration(
                columns=tuple(columns[index].label for index in selected),
                scale="row" if row_maxima is not None else "column",
                column_maxima=maxima,
                column_colors=colors,
                row_maxima=explicit_rows,
            ),
        ),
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
