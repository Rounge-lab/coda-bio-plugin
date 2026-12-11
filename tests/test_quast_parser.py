"""QUAST TSV structure, metric validation, and missingness semantics."""

import pytest

from coda_bio_plugin.quast.parser import (
    REPORT_FORMATS,
    QuastParseError,
    UnalignedCounts,
    metric_kind,
    parse_quast,
)


def test_report_preserves_order_labels_and_text() -> None:
    report = parse_quast(
        "Assembly\tAssembly B\tAssembly A\n"
        "# contigs\t0\t12\n"
        "    # c. relocations\t0\t2\n"
        "GC (%)\t42.50\t-\n"
    )

    assert report.format == "bio.quast_report"
    assert report.assemblies == ("Assembly B", "Assembly A")
    assert report.metric is None
    assert report.rows[1].label == "    # c. relocations"
    assert report.rows[1].key == "# c. relocations"
    assert report.find_row(" # c. relocations ") == report.rows[1]

    zero, count = report.rows[0].cells
    assert zero.text == "0"
    assert zero.value == 0
    assert not zero.unavailable
    assert count.value == 12

    percentage, unavailable = report.rows[2].cells
    assert percentage.text == "42.50"
    assert percentage.value == 42.5
    assert unavailable.value is None
    assert unavailable.unavailable
    assert report.find_row("NGA50") is None


@pytest.mark.parametrize("format_", sorted(REPORT_FORMATS))
def test_report_formats_share_layout(format_: str) -> None:
    report = parse_quast(
        "Assembly\tA\n# contigs\t10\n",
        format=format_,
    )
    assert report.format == format_
    assert report.rows[0].cells[0].value == 10


def test_compound_unaligned_counts() -> None:
    report = parse_quast(
        "Assembly\tA\tB\n# unaligned contigs\t933 + 18 part\t0 + 0 part\n"
    )
    assert report.rows[0].cells[0].text == "933 + 18 part"
    assert report.rows[0].cells[0].value == UnalignedCounts(933, 18)
    assert report.rows[0].cells[1].value == UnalignedCounts(0, 0)


def test_unknown_metrics_remain_literal() -> None:
    report = parse_quast(
        "Assembly\tA\tB\nFuture producer metric\tliteral text\t12.50\n"
    )
    assert report.rows[0].cells[0].text == "literal text"
    assert report.rows[0].cells[0].value is None
    assert not report.rows[0].cells[0].unavailable
    assert report.rows[0].cells[1].text == "12.50"
    assert report.rows[0].cells[1].value is None


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("# contigs (>= 1000 bp)", "integer"),
        ("Total length (>= 0 bp)", "integer"),
        ("    # c. relocations", "integer"),
        ("N50", "integer"),
        ("NGA90", "integer"),
        ("LGA50", "integer"),
        ("auNGA", "number"),
        ("Duplication ratio", "number"),
        ("# mismatches per 100 kbp", "number"),
        ("Genome fraction (%)", "percentage"),
        ("# unaligned contigs", "unaligned"),
        ("N0", None),
        ("N101", None),
        ("Unknown metric", None),
    ],
)
def test_metric_classification(label: str, expected: str | None) -> None:
    assert metric_kind(label) == expected


@pytest.mark.parametrize(
    ("label", "value", "message"),
    [
        ("# contigs", "-1", "non-negative integer"),
        ("# contigs", "1.5", "non-negative integer"),
        ("# contigs", "ten", "non-negative integer"),
        ("# contigs (>= 1000 bp)", "1.5", "non-negative integer"),
        ("Total length (>= 0 bp)", "-1", "non-negative integer"),
        ("NGA50", "nan", "non-negative integer"),
        ("GC (%)", "100.1", "at most 100"),
        ("Genome fraction (%)", "-0.1", "non-negative"),
        ("auN", "nan", "finite"),
        ("auNG", "inf", "finite"),
        ("Duplication ratio", "-1", "non-negative"),
        ("# mismatches per 100 kbp", "text", "numeric"),
        ("# unaligned contigs", "933", "FULL"),
        ("# unaligned contigs", "933 + 18", "FULL"),
        ("# unaligned contigs", "-1 + 18 part", "FULL"),
    ],
)
def test_invalid_recognized_metric(label: str, value: str, message: str) -> None:
    with pytest.raises(QuastParseError, match=message):
        parse_quast(f"Assembly\tA\n{label}\t{value}\n")


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "empty"),
        ("Assemblies\tA\n", "header"),
        ("Assembly\n", "header"),
        ("Assembly\t\n", "empty assembly"),
        ("Assembly\tA\t A \n", "duplicate assembly"),
        ("Assembly\tA\n# contigs\n", "expected 2 cells"),
        ("Assembly\tA\n# contigs\t1\t2\n", "expected 2 cells"),
        ("Assembly\tA\n\t1\n", "empty row label"),
        ("Assembly\tA\n# contigs\t\n", "empty cell"),
        ("Assembly\tA\nUnknown\t\n", "empty cell"),
        ("Assembly\tA\n# contigs\t1\n # contigs\t2\n", "duplicate row"),
        ("Assembly\tA\n\n# contigs\t1\n", "expected 2 cells"),
        ("Assembly\tA\nUnknown\tbad\x00text\n", "NUL"),
    ],
)
def test_invalid_structure(text: str, message: str) -> None:
    with pytest.raises(QuastParseError, match=message):
        parse_quast(text)


def test_crlf_and_trailing_blank_lines() -> None:
    report = parse_quast("Assembly\tA\r\n# contigs\t1\r\n\r\n")
    assert report.rows[0].cells[0].value == 1


def test_header_only_report_is_structurally_valid() -> None:
    report = parse_quast("Assembly\tA\n")
    assert report.assemblies == ("A",)
    assert report.rows == ()


def test_reference_free_report() -> None:
    report = parse_quast("Assembly\tA\n# contigs\t10\nN50\t10000\nGC (%)\t45.0\n")
    assert report.find_row("N50") is not None
    assert report.find_row("Reference length") is None


def test_reports_keep_independent_assembly_membership_and_values() -> None:
    combined = parse_quast("Assembly\tA\tB\n# misassemblies\t20\t0\n")
    reference = parse_quast("Assembly\tA\n# misassemblies\t21\n")
    assert combined.assemblies == ("A", "B")
    assert reference.assemblies == ("A",)
    assert combined.rows[0].cells[0].value == 20
    assert reference.rows[0].cells[0].value == 21


@pytest.mark.parametrize(
    ("metric", "value", "expected"),
    [
        ("genome_fraction", "42.50", 42.5),
        ("nga50", "10000", 10000),
        ("misassemblies", "0", 0),
        ("mismatches_per_100_kbp", "120.25", 120.25),
    ],
)
def test_summary_metrics(metric: str, value: str, expected: int | float) -> None:
    report = parse_quast(
        f"Assemblies\tB\tA\nReference alpha\t{value}\t-\n",
        format="bio.quast_summary",
        metric=metric,
    )
    assert report.metric == metric
    assert report.assemblies == ("B", "A")
    assert report.rows[0].label == "Reference alpha"
    assert report.rows[0].cells[0].value == expected
    assert report.rows[0].cells[1].unavailable


def test_all_unavailable_summary() -> None:
    report = parse_quast(
        "Assemblies\tA\tB\nReference alpha\t-\t-\nReference beta\t-\t-\n",
        format="bio.quast_summary",
        metric="nga50",
    )
    assert all(cell.unavailable for row in report.rows for cell in row.cells)


@pytest.mark.parametrize("metric", [None, "", "NGA50", "unknown"])
def test_summary_requires_supported_explicit_metric(metric: str | None) -> None:
    with pytest.raises(QuastParseError, match="summary metric"):
        parse_quast(
            "Assemblies\tA\nReference\t-\n",
            format="bio.quast_summary",
            metric=metric,
        )


def test_summary_validates_metric_values() -> None:
    with pytest.raises(QuastParseError, match="at most 100"):
        parse_quast(
            "Assemblies\tA\nReference\t101\n",
            format="bio.quast_summary",
            metric="genome_fraction",
        )


def test_summary_rejects_report_header() -> None:
    with pytest.raises(QuastParseError, match="header"):
        parse_quast(
            "Assembly\tA\nReference\t1\n",
            format="bio.quast_summary",
            metric="misassemblies",
        )


def test_report_rejects_summary_metric_parameter() -> None:
    with pytest.raises(QuastParseError, match="only supported"):
        parse_quast("Assembly\tA\n", metric="nga50")


def test_unsupported_format() -> None:
    with pytest.raises(QuastParseError, match="unsupported format"):
        parse_quast("Assembly\tA\n", format="unknown")
