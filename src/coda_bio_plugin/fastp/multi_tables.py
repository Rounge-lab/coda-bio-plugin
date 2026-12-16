"""Complete multi-fastp tables with presentation-only magnitude bars."""

import html
from dataclasses import dataclass

from workflow_coda.context import RenderContext
from workflow_coda.core.table import _controls_bar, _sort_icons_html

from ..shared.numbers import format_table_value
from ..shared.rendering import disclosure_html
from ..shared.tables import table_html
from .multi_parameters import FastpMultiRenderSpec
from .multi_rendering import SampleReport, SampleSection
from .parser import (
    FastpAdapterCutting,
    FastpFilteringResult,
    FastpInsertSize,
    FastpRead,
    FastpSummaryMetrics,
)

_NAMESPACE = "coda-bio"


@dataclass(frozen=True, slots=True)
class Cell:
    """Visible text, optional numeric magnitude, and row-span behavior."""

    text: str
    number: int | float | None = None
    rowspan: int = 1


@dataclass(frozen=True, slots=True)
class Column:
    """Displayed column and optional magnitude-bar scale."""

    label: str
    bars: bool = False
    maximum: int | float | None = None


def _numeric(value: int | float | None, *, percent: bool = False) -> Cell:
    if value is None:
        return Cell("Unavailable")
    number = value * 100 if percent else value
    return Cell(str(number), number)


def _availability(sample: SampleReport, present: bool, section: str) -> str:
    if sample.report is None:
        return sample.unavailable or "Artifact unavailable"
    return "Available" if present else f"Section {section!r} not reported"


def decorated_table_html(
    context: RenderContext,
    columns: tuple[Column, ...],
    rows: tuple[tuple[Cell, ...], ...],
    spec: FastpMultiRenderSpec,
) -> str:
    """Keep complete text while applying core table policies and neutral bars."""
    if any(len(row) != len(columns) for row in rows):
        raise ValueError("Multi-fastp table rows must match the column count")

    icons = _sort_icons_html(context)
    headers: list[str] = []
    maxima: list[int | float] = []
    for index, column in enumerate(columns):
        cells = tuple(row[index] for row in rows if row[index].rowspan != 0)
        numeric = bool(cells) and all(cell.number is not None for cell in cells)
        headers.append(
            f'<th scope="col" data-key="{html.escape(column.label, quote=True)}" '
            f'data-type="{"numeric" if numeric else "text"}">'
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

    def cell_html(cell: Cell, index: int) -> str:
        if cell.rowspan == 0:
            return ""

        decoration = ""
        maximum = maxima[index]
        if columns[index].bars and cell.number is not None and maximum > 0:
            width = min(100.0, max(0.0, cell.number / maximum * 100))
            decoration = (
                '<span class="coda-bio-fastp-multi__bar" aria-hidden="true" '
                f'style="width: {width:.12g}%;"></span>'
            )

        span = f' rowspan="{cell.rowspan}"' if cell.rowspan > 1 else ""
        text = (
            format_table_value(cell.text, spec.round_digits)
            if cell.number is not None
            else cell.text
        )
        return (
            f'<td class="coda-bio-fastp-multi__cell"{span}>'
            f'{decoration}<span class="coda-bio-fastp-multi__value">'
            f"{html.escape(text)}</span></td>"
        )

    body = "".join(
        "<tr>"
        + "".join(cell_html(cell, index) for index, cell in enumerate(row))
        + "</tr>"
        for row in rows
    )
    limit = (
        f' data-max-visible-rows="{spec.max_visible_rows}"'
        if spec.max_visible_rows is not None
        else ""
    )
    palette = html.escape(
        f"--fastp-multi-light: {context.theme.light.series[0]}; "
        f"--fastp-multi-dark: {context.theme.dark.series[0]}",
        quote=True,
    )
    return (
        '<div class="coda-table coda-bio-fastp-multi__table" '
        f'data-copy-rows="{spec.copy_rows}"{limit} style="{palette}">'
        f"{_controls_bar(context)}"
        '<div class="coda-table__viewport"><table><thead><tr>'
        f"{''.join(headers)}</tr></thead><tbody>{body}</tbody>"
        "</table></div></div>"
    )


def plain_table_html(
    context: RenderContext,
    headers: tuple[str, ...],
    rows: tuple[tuple[str, ...], ...],
    spec: FastpMultiRenderSpec,
) -> str:
    """Apply the placement's policies to a complete plain-text table."""
    return table_html(
        context,
        headers,
        rows,
        artifact_type="bio.fastp",
        max_visible_rows=spec.max_visible_rows,
        copy_rows=spec.copy_rows,
        round_digits=spec.round_digits,
    )


def _summary_cells(metrics: FastpSummaryMetrics | None) -> tuple[Cell, ...]:
    if metrics is None:
        return tuple(Cell("Unavailable") for _ in range(9))
    return (
        _numeric(metrics.total_reads),
        _numeric(metrics.total_bases),
        _numeric(metrics.q20_bases),
        _numeric(metrics.q30_bases),
        _numeric(metrics.q20_rate, percent=True),
        _numeric(metrics.q30_rate, percent=True),
        _numeric(metrics.gc_content, percent=True),
        _numeric(metrics.read1_mean_length),
        _numeric(metrics.read2_mean_length),
    )


def overview_html(
    context: RenderContext,
    cohort: tuple[SampleReport, ...],
    spec: FastpMultiRenderSpec,
) -> str:
    """Two rows per sample, with merged identity and metadata-only details."""
    measures = (
        ("Reads", None),
        ("Bases", None),
        ("Q20 bases", None),
        ("Q30 bases", None),
        ("Q20 (%)", 100),
        ("Q30 (%)", 100),
        ("GC (%)", 100),
        ("Read 1 mean length (bp)", None),
        ("Read 2 mean length (bp)", None),
    )
    columns = (
        Column("Sample"),
        Column("Stage"),
        *(Column(label, bars=True, maximum=maximum) for label, maximum in measures),
        Column("Availability"),
    )

    rows: list[tuple[Cell, ...]] = []
    details: list[tuple[str, ...]] = []

    for sample in cohort:
        label = sample.address.binding.value
        summary = sample.report.summary if sample.report is not None else None
        availability = _availability(sample, summary is not None, "summary")

        for index, (stage, metrics) in enumerate(
            (
                (
                    "Before",
                    summary.before_filtering if summary is not None else None,
                ),
                (
                    "After",
                    summary.after_filtering if summary is not None else None,
                ),
            )
        ):
            rows.append(
                (
                    Cell(label, rowspan=2) if index == 0 else Cell("", rowspan=0),
                    Cell(stage),
                    *_summary_cells(metrics),
                    (
                        Cell(availability, rowspan=2)
                        if index == 0
                        else Cell("", rowspan=0)
                    ),
                )
            )

        details.extend(
            (
                (
                    label,
                    "fastp version",
                    "Metadata",
                    (
                        summary.fastp_version or "Not reported"
                        if summary is not None
                        else "Unavailable"
                    ),
                ),
                (
                    label,
                    "Sequencing",
                    "Metadata",
                    (
                        summary.sequencing or "Not reported"
                        if summary is not None
                        else "Unavailable"
                    ),
                ),
            )
        )

    extra = disclosure_html(
        context,
        "Additional summary",
        plain_table_html(
            context,
            ("Sample", "Measure", "Stage", "Value"),
            tuple(details),
            spec,
        ),
        namespace=_NAMESPACE,
    )
    return decorated_table_html(context, columns, tuple(rows), spec) + extra


def duplication_html(
    context: RenderContext,
    cohort: tuple[SampleReport, ...],
    spec: FastpMultiRenderSpec,
) -> str:
    rows: list[tuple[Cell, ...]] = []
    for sample in cohort:
        duplication = sample.report.duplication if sample.report is not None else None
        rows.append(
            (
                Cell(sample.address.binding.value),
                _numeric(
                    duplication.rate if duplication is not None else None,
                    percent=True,
                ),
                Cell(_availability(sample, duplication is not None, "duplication")),
            )
        )
    return decorated_table_html(
        context,
        (
            Column("Sample"),
            Column("Duplication (%)", bars=True, maximum=100),
            Column("Availability"),
        ),
        tuple(rows),
        spec,
    )


def _sequence(value: str | None) -> str:
    if value is None:
        return "Not reported"
    return value if value else "Reported as empty"


def adapter_cutting_html(
    context: RenderContext,
    samples: tuple[SampleSection[FastpAdapterCutting], ...],
    spec: FastpMultiRenderSpec,
) -> str:
    totals: list[tuple[Cell, ...]] = []
    sequences: list[tuple[str, ...]] = []
    counts: list[tuple[str, ...]] = []
    for sample in samples:
        label = sample.sample.address.binding.value
        adapters = sample.section
        totals.append(
            (
                Cell(label),
                _numeric(
                    adapters.adapter_trimmed_reads if adapters is not None else None
                ),
                _numeric(
                    adapters.adapter_trimmed_bases if adapters is not None else None
                ),
                Cell(sample.unavailable or "Available"),
            )
        )
        if adapters is None:
            sequences.append((label, "Unavailable", "Unavailable"))
            counts.append(
                (label, "Unavailable", "", "", sample.unavailable or "Unavailable")
            )
            continue

        for mate, sequence, mapping in (
            ("Read 1", adapters.read1_adapter_sequence, adapters.read1_adapter_counts),
            ("Read 2", adapters.read2_adapter_sequence, adapters.read2_adapter_counts),
        ):
            sequences.append((label, mate, _sequence(sequence)))
            if mapping is None:
                counts.append((label, mate, "", "", "Not reported"))
            elif not mapping:
                counts.append((label, mate, "", "", "No entries reported"))
            else:
                counts.extend(
                    (label, mate, sequence, str(count), "Reported")
                    for sequence, count in mapping.items()
                )

    body = decorated_table_html(
        context,
        (
            Column("Sample"),
            Column("Adapter-trimmed reads", bars=True),
            Column("Adapter-trimmed bases", bars=True),
            Column("Availability"),
        ),
        tuple(totals),
        spec,
    )
    for title, headers, rows in (
        (
            "Reported adapter sequences",
            ("Sample", "Mate", "Sequence"),
            tuple(sequences),
        ),
        (
            "Reported adapter counts",
            ("Sample", "Mate", "Sequence", "Count", "Availability"),
            tuple(counts),
        ),
    ):
        body += disclosure_html(
            context,
            title,
            plain_table_html(context, headers, rows, spec),
            namespace=_NAMESPACE,
        )
    return body


def section_availability_html[T](
    context: RenderContext,
    samples: tuple[SampleSection[T], ...],
    spec: FastpMultiRenderSpec,
) -> str:
    return plain_table_html(
        context,
        ("Sample", "Availability"),
        tuple(
            (
                sample.sample.address.binding.value,
                sample.unavailable or "Available",
            )
            for sample in samples
        ),
        spec,
    )


def insert_metadata_html(
    context: RenderContext,
    samples: tuple[SampleSection[FastpInsertSize], ...],
    spec: FastpMultiRenderSpec,
) -> str:
    rows: list[tuple[Cell, ...]] = []
    for sample in samples:
        insert = sample.section
        availability = sample.unavailable or (
            "Available"
            if insert is not None and insert.histogram
            else "No histogram bins"
        )
        rows.append(
            (
                Cell(sample.sample.address.binding.value),
                _numeric(insert.peak if insert is not None else None),
                _numeric(insert.unknown if insert is not None else None),
                Cell(availability),
            )
        )
    return decorated_table_html(
        context,
        (
            Column("Sample"),
            Column("Reported peak (bp)"),
            Column("Reported unknown count"),
            Column("Histogram availability"),
        ),
        tuple(rows),
        spec,
    )


def read_metadata_html(
    context: RenderContext,
    samples: tuple[SampleSection[FastpRead], ...],
    spec: FastpMultiRenderSpec,
) -> str:
    rows: list[tuple[Cell, ...]] = []
    for sample in samples:
        read = sample.section
        rows.append(
            (
                Cell(sample.sample.address.binding.value),
                _numeric(read.total_reads if read is not None else None),
                _numeric(read.total_bases if read is not None else None),
                _numeric(read.q20_bases if read is not None else None),
                _numeric(read.q30_bases if read is not None else None),
                _numeric(read.q40_bases if read is not None else None),
                _numeric(read.total_cycles if read is not None else None),
                Cell(
                    sample.unavailable
                    or (
                        "No cycles"
                        if read is not None and not read.total_cycles
                        else "Available"
                    )
                ),
            )
        )
    return decorated_table_html(
        context,
        tuple(
            Column(label)
            for label in (
                "Sample",
                "Reads",
                "Bases",
                "Q20 bases",
                "Q30 bases",
                "Q40 bases",
                "Cycles",
                "Availability",
            )
        ),
        tuple(rows),
        spec,
    )


def filtering_metadata_html(
    context: RenderContext,
    samples: tuple[SampleSection[FastpFilteringResult], ...],
    spec: FastpMultiRenderSpec,
) -> str:
    """Identify absent optional outcomes without converting them to zero."""
    return plain_table_html(
        context,
        ("Sample", "Availability", "Too long outcome"),
        tuple(
            (
                sample.sample.address.binding.value,
                sample.unavailable or "Available",
                (
                    str(sample.section.too_long_reads)
                    if sample.section is not None
                    and sample.section.too_long_reads is not None
                    else "Not reported"
                    if sample.section is not None
                    else "Unavailable"
                ),
            )
            for sample in samples
        ),
        spec,
    )
