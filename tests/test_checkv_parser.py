"""CheckV source preservation and structural validation."""

from pathlib import Path

import pytest

from coda_bio_plugin.checkv.parser import (
    REQUIRED_COLUMNS,
    CheckvParseError,
    parse_checkv,
)

EXAMPLE = Path("docs/examples/checkv/quality_summary.tsv")

VALID = {
    "contig_id": "contig-1",
    "contig_length": "10000",
    "provirus": "No",
    "proviral_length": "NA",
    "gene_count": "10",
    "viral_genes": "3",
    "host_genes": "0",
    "checkv_quality": "High-quality",
    "miuvig_quality": "High-quality",
    "completeness": "95.125",
    "completeness_method": "AAI-based (high-confidence)",
    "contamination": "0.0",
    "kmer_freq": "1.0",
    "warnings": "",
}


def tsv(
    updates: dict[str, str] | None = None,
    *,
    header: tuple[str, ...] = REQUIRED_COLUMNS,
) -> str:
    values = {**VALID, **(updates or {})}
    return (
        "\t".join(header) + "\n" + "\t".join(values[column] for column in header) + "\n"
    )


def test_example_parses() -> None:
    report = parse_checkv(EXAMPLE.read_text(encoding="utf-8"))
    assert report.header == REQUIRED_COLUMNS
    assert len(report.rows) == 195
    assert (
        sum(report.cell(row, "completeness").number is not None for row in report.rows)
        == 192
    )
    assert (
        sum(bool(report.cell(row, "warnings").text.strip()) for row in report.rows)
        == 37
    )


def test_reordered_extra_columns_and_original_text() -> None:
    header = ("Extra <header>", *reversed(REQUIRED_COLUMNS))
    report = parse_checkv(
        tsv(
            {
                "Extra <header>": "keep & this",
                "contig_length": "010000",
                "completeness": "9.5125e1",
                "warnings": "  warning & detail  ",
            },
            header=header,
        )
    )
    assert report.header == header
    row = report.rows[0]
    assert report.cell(row, "Extra <header>").text == "keep & this"
    assert report.cell(row, "Extra <header>").number is None
    assert report.cell(row, "contig_length").text == "010000"
    assert report.cell(row, "contig_length").number == 10000
    assert report.cell(row, "completeness").text == "9.5125e1"
    assert report.cell(row, "completeness").number == 95.125
    assert report.cell(row, "warnings").text == "  warning & detail  "


def test_trailing_empty_warning_and_row_order() -> None:
    first = tsv()
    second = tsv({"contig_id": "contig-2"}).splitlines()[1]
    report = parse_checkv(first + "\n \t \n" + second + "\n")
    assert [report.cell(row, "contig_id").text for row in report.rows] == [
        "contig-1",
        "contig-2",
    ]
    assert all(report.cell(row, "warnings").text == "" for row in report.rows)


def test_header_only_is_valid() -> None:
    report = parse_checkv("\t".join(REQUIRED_COLUMNS) + "\n\n")
    assert report.header == REQUIRED_COLUMNS
    assert report.rows == ()


def test_optional_numeric_na_and_literal_method() -> None:
    report = parse_checkv(
        tsv(
            {
                "completeness": "NA",
                "contamination": "NA",
                "kmer_freq": "NA",
                "completeness_method": "Future method <name>",
            }
        )
    )
    row = report.rows[0]
    for column in (
        "proviral_length",
        "completeness",
        "contamination",
        "kmer_freq",
    ):
        assert report.cell(row, column).text == "NA"
        assert report.cell(row, column).number is None
    assert report.cell(row, "completeness_method").text == "Future method <name>"


def test_valid_provirus_and_percentage_tolerance() -> None:
    report = parse_checkv(
        tsv(
            {
                "provirus": "Yes",
                "proviral_length": "10000",
                "completeness": "100.000000005",
            }
        )
    )
    assert report.cell(report.rows[0], "proviral_length").number == 10000
    assert report.cell(report.rows[0], "completeness").number == 100.000000005


@pytest.mark.parametrize(
    ("updates", "message"),
    [
        ({"contig_id": "  "}, "visible text"),
        ({"provirus": "yes"}, "provirus must be"),
        ({"checkv_quality": "Unknown"}, "unknown checkv_quality"),
        ({"miuvig_quality": "Low-quality"}, "unknown miuvig_quality"),
        ({"completeness_method": " "}, "must contain text or NA"),
        ({"contig_length": "NA"}, "must be an integer"),
        ({"contig_length": "1.0"}, "must be an integer"),
        ({"contig_length": "-1"}, "must be an integer"),
        ({"contig_length": "0"}, "must be positive"),
        ({"gene_count": "NA"}, "must be an integer"),
        ({"completeness": "bad"}, "must be numeric or NA"),
        ({"completeness": "nan"}, "must be finite"),
        ({"contamination": "inf"}, "must be finite"),
        ({"kmer_freq": "-0.1"}, "must be non-negative"),
        ({"completeness": "100.0001"}, "must not exceed 100"),
        ({"contamination": "101"}, "must not exceed 100"),
        ({"provirus": "Yes"}, "requires proviral_length"),
        ({"proviral_length": "100"}, "must be NA when provirus is No"),
        (
            {"provirus": "Yes", "proviral_length": "10001"},
            "exceeds contig_length",
        ),
        (
            {"provirus": "Yes", "proviral_length": "0"},
            "must be positive",
        ),
        (
            {"viral_genes": "8", "host_genes": "3"},
            "exceeds gene_count",
        ),
    ],
)
def test_invalid_cells_teach(
    updates: dict[str, str],
    message: str,
) -> None:
    with pytest.raises(CheckvParseError, match=message) as caught:
        parse_checkv(tsv(updates))
    assert "line 2:" in str(caught.value)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "missing TSV header"),
        ("\n", "missing TSV header"),
        ("contig_id\n", "missing required columns"),
        (
            "\t".join((*REQUIRED_COLUMNS, "")) + "\n",
            "empty column name",
        ),
        (
            "\t".join((*REQUIRED_COLUMNS, "contig_id")) + "\n",
            "duplicate column names",
        ),
        (tsv().rstrip("\n\t") + "\n", "row has 13 fields"),
        (tsv() + tsv().splitlines()[1] + "\n", "duplicate contig_id"),
    ],
)
def test_invalid_structure(text: str, message: str) -> None:
    with pytest.raises(CheckvParseError, match=message):
        parse_checkv(text)
