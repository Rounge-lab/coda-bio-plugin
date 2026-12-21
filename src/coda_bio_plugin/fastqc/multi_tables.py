"""Complete multi-FastQC tables with presentation-only cell decoration."""

import html
import math
from dataclasses import dataclass
from decimal import Decimal

from workflow_coda.context import RenderContext
from workflow_coda.core.table_decoration import TableDecoration
from workflow_coda.core.table_parameters import TableValuePolicy
from workflow_coda.core.table_rendering import (
    TableCellPresentation,
    TableColumn,
    TablePolicy,
    table_html,
)
from workflow_coda.core.table_values import column_type, infer_value
from workflow_coda.errors import ArtifactReadError

from .multi_parameters import MultiRenderSpec
from .multi_rendering import SampleModule, SampleReport
from .parser import MODULE_NAMES, FastqcModule
from .rendering import STATUS_PRESENTATION


@dataclass(frozen=True, slots=True)
class Cell:
    """Plain cell text plus optional presentation and numeric magnitude."""

    text: str
    number: float | None = None
    status: str | None = None


@dataclass(frozen=True, slots=True)
class Column:
    """A displayed column and its optional bar scale."""

    label: str
    numeric: bool = False
    bars: bool = False
    maximum: float | None = None


def _status_cell(status: str | None) -> Cell:
    if status is None:
        return Cell("Unavailable")
    return Cell(STATUS_PRESENTATION[status][2], status=status)


def _table_decoration(
    context: RenderContext,
    columns: tuple[Column, ...],
    rows: tuple[tuple[Cell, ...], ...],
    values: TableValuePolicy,
    bar_series_index: int | None,
) -> TableDecoration | None:
    """Select eligible bars without shifting original palette positions."""
    selected = tuple(
        (index, column)
        for index, column in enumerate(columns)
        if column.numeric
        and column.bars
        and column_type(
            tuple(
                infer_value(row[index].text, na_tokens=values.na_tokens) for row in rows
            )
        )
        == "numeric"
    )
    if not selected:
        return None

    palette_length = len(context.theme.light.series)
    return TableDecoration(
        columns=tuple(column.label for _index, column in selected),
        column_maxima=tuple(
            (column.label, Decimal(str(column.maximum)))
            for _index, column in selected
            if column.maximum is not None
        ),
        column_colors=tuple(
            (
                column.label,
                f"series-{
                    (index if bar_series_index is None else bar_series_index)
                    % palette_length
                    + 1
                }",
            )
            for index, column in selected
        ),
    )


def _table_presentations(
    rows: tuple[tuple[Cell, ...], ...],
) -> tuple[TableCellPresentation, ...]:
    """Map only producer-reported statuses to structured presentation."""
    presentations = []
    for row_index, row in enumerate(rows):
        for column_index, cell in enumerate(row):
            if cell.status is None:
                continue
            icon_name, token, _label = STATUS_PRESENTATION[cell.status]
            presentations.append(
                TableCellPresentation(
                    row_index=row_index,
                    column_index=column_index,
                    icon_name=icon_name,
                    color=token,
                )
            )
    return tuple(presentations)


def decorated_table_html(
    context: RenderContext,
    columns: tuple[Column, ...],
    rows: tuple[tuple[Cell, ...], ...],
    spec: MultiRenderSpec,
    *,
    bar_series_index: int | None = None,
) -> str:
    """Render complete source values through core's public table API.

    Literal columns bypass inference. Numeric columns recognize
    unavailable values as missing; mixed range columns remain text
    and receive no magnitude decoration.
    """
    if any(len(row) != len(columns) for row in rows):
        raise ValueError("Multi-FastQC table rows must match the column count")

    values = TableValuePolicy(
        round_digits=spec.round_digits,
        na_values=("Unavailable",),
    )
    return table_html(
        context,
        tuple(
            TableColumn(column.label, force_text=not column.numeric)
            for column in columns
        ),
        tuple(tuple(cell.text for cell in row) for row in rows),
        policy=TablePolicy(
            values=values,
            max_visible_rows=spec.max_visible_rows,
            copy_rows=spec.copy_rows,
            decoration=_table_decoration(
                context,
                columns,
                rows,
                values,
                bar_series_index,
            ),
        ),
        cell_presentations=_table_presentations(rows),
    )


def _module_availability(sample: SampleModule) -> str:
    if sample.module is None:
        return sample.unavailable or "Module unavailable"
    if not sample.module.rows:
        return "This module contains no data rows."
    return "Available"


def module_status_html(
    context: RenderContext,
    samples: tuple[SampleModule, ...],
    spec: MultiRenderSpec,
) -> str:
    rows = tuple(
        (
            Cell(sample.sample.address.binding.value),
            _status_cell(sample.module.status if sample.module is not None else None),
            Cell(_module_availability(sample)),
        )
        for sample in samples
    )
    return decorated_table_html(
        context,
        (Column("Sample"), Column("Status"), Column("Availability")),
        rows,
        spec,
    )


def overview_html(
    context: RenderContext,
    cohort: tuple[SampleReport, ...],
    spec: MultiRenderSpec,
) -> str:
    columns = (
        Column("Sample"),
        Column("FastQC version"),
        *(Column(name) for name in MODULE_NAMES),
        *(
            Column(label, numeric=True)
            for label in ("Pass", "Warn", "Fail", "Unavailable")
        ),
        Column("Availability"),
    )
    rows = []
    for sample in cohort:
        modules = (
            {module.name: module for module in sample.report.modules}
            if sample.report is not None
            else {}
        )
        statuses = [
            modules[name].status if name in modules else None for name in MODULE_NAMES
        ]
        counts = [
            sum(status == wanted for status in statuses)
            for wanted in ("pass", "warn", "fail", None)
        ]
        rows.append(
            (
                Cell(sample.address.binding.value),
                Cell(
                    sample.report.version
                    if sample.report is not None
                    else "Unavailable"
                ),
                *(_status_cell(status) for status in statuses),
                *(Cell(str(count), number=float(count)) for count in counts),
                Cell(
                    "Available"
                    if sample.report is not None
                    else sample.unavailable or "Artifact unavailable"
                ),
            )
        )

    additional = []
    for sample in cohort:
        if sample.report is None:
            continue
        for module in sample.report.modules:
            if module.name not in MODULE_NAMES:
                additional.append(
                    "<li>"
                    f"{html.escape(sample.address.binding.value)} — "
                    f"{html.escape(module.name)}: "
                    f"{html.escape(STATUS_PRESENTATION[module.status][2])}"
                    "</li>"
                )
    disclosure = (
        '<details class="coda-bio-fastqc-multi__additional">'
        "<summary>Additional modules</summary>"
        f"<ul>{''.join(additional)}</ul></details>"
        if additional
        else ""
    )
    return decorated_table_html(context, columns, tuple(rows), spec) + disclosure


def _measure(module: FastqcModule | None, name: str) -> str | None:
    if module is None:
        return None
    return next((row[1] for row in module.rows if row[0] == name), None)


def _numeric_cell(
    value: str | None,
    *,
    label: str,
    sample: SampleReport,
    percentage: bool = False,
) -> Cell:
    if value is None:
        return Cell("Unavailable")
    try:
        number = float(value)
    except ValueError as exc:
        raise ArtifactReadError(
            f"Multi-FastQC: artifact {sample.address.artifact_type!r} "
            f"has non-numeric {label!r}: {value!r}"
        ) from exc
    if not math.isfinite(number) or number < 0 or (percentage and number > 100):
        raise ArtifactReadError(
            f"Multi-FastQC: artifact {sample.address.artifact_type!r} "
            f"has invalid {label!r}: {value!r}"
        )
    return Cell(value, number=number)


def _duplication_cell(sample: SampleReport) -> Cell:
    module = (
        sample.report.find_module("Sequence Duplication Levels")
        if sample.report is not None
        else None
    )
    value = (
        next(
            (
                value
                for key, value in module.metadata
                if key == "Total Deduplicated Percentage"
            ),
            None,
        )
        if module is not None
        else None
    )
    if value is None:
        return Cell("Unavailable")
    # The FastQC parser has already validated this percentage.
    duplication = 100 - float(value)
    return Cell(format(duplication, ".12g"), number=duplication)


def basic_statistics_html(
    context: RenderContext,
    cohort: tuple[SampleReport, ...],
    spec: MultiRenderSpec,
) -> str:
    columns = (
        Column("Sample"),
        Column("Status"),
        Column("Availability"),
        Column("Total sequences", numeric=True, bars=True),
        Column("Sequences flagged as poor quality", numeric=True, bars=True),
        Column("Sequence length", numeric=True, bars=True),
        Column("GC percentage", numeric=True, bars=True, maximum=100),
        Column("Duplication percentage", numeric=True, bars=True, maximum=100),
    )
    rows = []
    main_measures = {
        "Total Sequences",
        "Sequences flagged as poor quality",
        "Sequence length",
        "%GC",
    }
    for sample in cohort:
        module = (
            sample.report.find_module("Basic Statistics")
            if sample.report is not None
            else None
        )
        length = _measure(module, "Sequence length")
        length_cell = (
            Cell(length)
            if length is not None and "-" in length
            else _numeric_cell(
                length,
                label="Sequence length",
                sample=sample,
            )
        )
        rows.append(
            (
                Cell(sample.address.binding.value),
                _status_cell(module.status if module is not None else None),
                Cell(
                    sample.unavailable or "Basic Statistics module unavailable"
                    if module is None
                    else (
                        "Available"
                        if module.rows
                        else "This module contains no data rows."
                    )
                ),
                _numeric_cell(
                    _measure(module, "Total Sequences"),
                    label="Total Sequences",
                    sample=sample,
                ),
                _numeric_cell(
                    _measure(module, "Sequences flagged as poor quality"),
                    label="Sequences flagged as poor quality",
                    sample=sample,
                ),
                length_cell,
                _numeric_cell(
                    _measure(module, "%GC"),
                    label="%GC",
                    sample=sample,
                    percentage=True,
                ),
                _duplication_cell(sample),
            )
        )

    measures = tuple(
        dict.fromkeys(
            measure
            for sample in cohort
            if sample.report is not None
            for module in sample.report.modules
            if module.name == "Basic Statistics"
            for measure, _value in module.rows
            if measure not in main_measures
        )
    )
    additional = ""
    if measures:
        detail_rows: list[tuple[Cell, ...]] = []
        for sample in cohort:
            module = (
                sample.report.find_module("Basic Statistics")
                if sample.report is not None
                else None
            )
            detail_rows.append(
                (
                    Cell(sample.address.binding.value),
                    *(
                        Cell(value if value is not None else "Unavailable")
                        for measure in measures
                        for value in (_measure(module, measure),)
                    ),
                )
            )
        additional = (
            '<details class="coda-bio-fastqc-multi__additional">'
            "<summary>Additional reported statistics</summary>"
            + decorated_table_html(
                context,
                (Column("Sample"), *(Column(measure) for measure in measures)),
                tuple(detail_rows),
                spec,
            )
            + "</details>"
        )
    explanation = (
        '<p class="coda-bio__explanation">'
        "Duplication percentage is derived as 100 minus FastQC’s reported "
        "Total Deduplicated Percentage. Percentage bars use a 0–100 scale; "
        "other numeric bars use the largest available value in their column. "
        "Sequence-length ranges remain literal text. "
        "Numeric bars use a theme series color to show magnitude, "
        "not a QC judgment. Only the Status column represents FastQC’s "
        "reported module decision.</p>"
    )
    return (
        decorated_table_html(
            context,
            columns,
            tuple(rows),
            spec,
            bar_series_index=0,
        )
        + explanation
        + additional
    )


def overrepresented_sequences_html(
    context: RenderContext,
    cohort: tuple[SampleReport, ...],
    spec: MultiRenderSpec,
) -> str:
    columns = (
        Column("Sample"),
        Column("Status"),
        Column("Sequence"),
        Column("Count", numeric=True),
        Column("Percentage", numeric=True),
        Column("Possible Source"),
    )
    rows = []
    for sample in cohort:
        module = (
            sample.report.find_module("Overrepresented sequences")
            if sample.report is not None
            else None
        )
        if module is None:
            continue
        indices = (
            {
                name: module.header.index(name)
                for name in ("Sequence", "Count", "Percentage", "Possible Source")
            }
            if module.rows
            else {}
        )
        for row in module.rows:
            count = row[indices["Count"]]
            percentage = row[indices["Percentage"]]
            rows.append(
                (
                    Cell(sample.address.binding.value),
                    _status_cell(module.status),
                    Cell(row[indices["Sequence"]]),
                    Cell(count, number=float(count)),
                    Cell(percentage, number=float(percentage)),
                    Cell(row[indices["Possible Source"]]),
                )
            )
    table = decorated_table_html(context, columns, tuple(rows), spec)
    empty = (
        '<p class="coda-bio__empty">'
        "No overrepresented-sequence rows were supplied by the available modules."
        "</p>"
        if not rows
        else ""
    )
    return table + empty
