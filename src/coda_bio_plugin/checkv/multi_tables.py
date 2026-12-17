"""Per-sample CheckV counts and complete combined source tables."""

from collections import Counter

from workflow_coda.context import RenderContext

from ..shared.rendering import TablePolicy
from .cohort import SampleReport
from .parser import NUMERIC_COLUMNS, QUALITY_ORDER, QUALITY_TOKENS, CheckvCell
from .tables import Column, decorated_table_html


def availability_html(
    context: RenderContext,
    samples: tuple[SampleReport, ...],
    policy: TablePolicy,
    dimension: str,
) -> str:
    rows = tuple(
        (
            CheckvCell(sample.address.binding.value),
            CheckvCell(
                (sample.unavailable or "Artifact unavailable")
                if sample.report is None
                else (
                    "Available" if sample.report.rows else "Available; no sequence rows"
                )
            ),
        )
        for sample in samples
    )
    return decorated_table_html(
        context,
        (Column(dimension), Column("Availability")),
        rows,
        policy=policy,
    )


def count_data(
    samples: tuple[SampleReport, ...],
    *,
    methods: bool,
) -> tuple[tuple[str, ...], tuple[Counter[str] | None, ...]]:
    column = "completeness_method" if methods else "checkv_quality"
    counts = tuple(
        Counter(sample.report.cell(row, column).text for row in sample.report.rows)
        if sample.report is not None
        else None
        for sample in samples
    )
    categories = QUALITY_ORDER
    if methods:
        observed = {
            method
            for sample_counts in counts
            if sample_counts is not None
            for method in sample_counts
        }
        categories = tuple(sorted(observed - {"NA"}))
        if "NA" in observed:
            categories += ("NA",)
    return categories, counts


def counts_table_html(
    context: RenderContext,
    samples: tuple[SampleReport, ...],
    policy: TablePolicy,
    dimension: str,
    *,
    methods: bool,
) -> str:
    categories, counts = count_data(samples, methods=methods)
    columns = (
        Column(dimension),
        *(
            Column(
                "Not available" if methods and category == "NA" else category,
                bars=True,
                token=None if methods else QUALITY_TOKENS[category],
            )
            for category in categories
        ),
        Column("Total sequences", bars=True),
    )
    rows = tuple(
        (
            CheckvCell(sample.address.binding.value),
            *(
                CheckvCell(str(sample_counts[category]), sample_counts[category])
                if sample_counts is not None
                else CheckvCell("Unavailable")
                for category in categories
            ),
            (
                CheckvCell(str(len(sample.report.rows)), len(sample.report.rows))
                if sample.report is not None
                else CheckvCell("Unavailable")
            ),
        )
        for sample, sample_counts in zip(samples, counts, strict=True)
    )
    return decorated_table_html(context, columns, rows, policy=policy)


def source_table_html(
    context: RenderContext,
    samples: tuple[SampleReport, ...],
    policy: TablePolicy,
    dimension: str,
) -> str:
    header = tuple(
        dict.fromkeys(
            column
            for sample in samples
            if sample.report is not None
            for column in sample.report.header
        )
    )
    # Prefix the binding heading to avoid collisions with source columns.
    columns = (
        Column(f"Dimension: {dimension}"),
        *(
            Column(
                column,
                bars=column in NUMERIC_COLUMNS,
                maximum=(100 if column in {"completeness", "contamination"} else None),
            )
            for column in header
        ),
    )
    rows = tuple(
        (
            CheckvCell(sample.address.binding.value),
            *(
                sample.report.cell(row, column)
                if column in sample.report.header
                else CheckvCell("Column not supplied")
                for column in header
            ),
        )
        for sample in samples
        if sample.report is not None
        for row in sample.report.rows
    )
    return decorated_table_html(context, columns, rows, policy=policy)
