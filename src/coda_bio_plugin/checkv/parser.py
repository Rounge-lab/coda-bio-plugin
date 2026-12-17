"""Parse CheckV quality_summary.tsv without recomputing quality assignments.

Original cells and column order are preserved for source tables. Recognized
numeric fields are also parsed for validation and figures. Header-only
artifacts are valid empty results.
"""

import math
import re
from dataclasses import dataclass
from typing import Final

FORMAT: Final[str] = "bio.checkv_quality_summary"

QUALITY_ORDER: Final[tuple[str, ...]] = (
    "Complete",
    "High-quality",
    "Medium-quality",
    "Low-quality",
    "Not-determined",
)

QUALITY_TOKENS: Final[dict[str, str]] = {
    "Complete": "success",
    "High-quality": "success",
    "Medium-quality": "warning",
    "Low-quality": "danger",
    "Not-determined": "muted",
}

REQUIRED_COLUMNS: Final[tuple[str, ...]] = (
    "contig_id",
    "contig_length",
    "provirus",
    "proviral_length",
    "gene_count",
    "viral_genes",
    "host_genes",
    "checkv_quality",
    "miuvig_quality",
    "completeness",
    "completeness_method",
    "contamination",
    "kmer_freq",
    "warnings",
)

INTEGER_COLUMNS: Final[frozenset[str]] = frozenset(
    {
        "contig_length",
        "proviral_length",
        "gene_count",
        "viral_genes",
        "host_genes",
    }
)

NUMERIC_COLUMNS: Final[frozenset[str]] = INTEGER_COLUMNS | {
    "completeness",
    "contamination",
    "kmer_freq",
}

OPTIONAL_NUMERIC_COLUMNS: Final[frozenset[str]] = frozenset(
    {"proviral_length", "completeness", "contamination", "kmer_freq"}
)

_INTEGER: Final[re.Pattern[str]] = re.compile(r"[0-9]+")
_PERCENT_TOLERANCE: Final[float] = 1e-8
_MIUVIG_QUALITIES: Final[frozenset[str]] = frozenset(
    {"Complete", "High-quality", "Genome-fragment"}
)


class CheckvParseError(ValueError):
    """The artifact does not conform to the supported quality-summary schema."""


@dataclass(frozen=True, slots=True)
class CheckvCell:
    """Original cell text and an optional validated numeric value."""

    text: str
    number: int | float | None = None


@dataclass(frozen=True, slots=True)
class CheckvRow:
    """One sequence in artifact column order."""

    cells: tuple[CheckvCell, ...]


@dataclass(frozen=True, slots=True)
class CheckvReport:
    """Validated quality-summary rows and original column order."""

    header: tuple[str, ...]
    rows: tuple[CheckvRow, ...]

    def cell(self, row: CheckvRow, column: str) -> CheckvCell:
        """Return a cell using its exact source column name."""
        return row.cells[self.header.index(column)]


def _fail(line: int, message: str) -> CheckvParseError:
    return CheckvParseError(f"CheckV quality summary line {line}: {message}")


def _number(text: str, column: str, line: int) -> int | float | None:
    if text == "NA" and column in OPTIONAL_NUMERIC_COLUMNS:
        return None

    if column in INTEGER_COLUMNS:
        if _INTEGER.fullmatch(text) is None:
            raise _fail(line, f"{column!r} must be an integer, got {text!r}")
        value: int | float = int(text)
    else:
        try:
            value = float(text)
        except ValueError as exc:
            raise _fail(
                line, f"{column!r} must be numeric or NA, got {text!r}"
            ) from exc
        if not math.isfinite(value):
            raise _fail(line, f"{column!r} must be finite, got {text!r}")

    if value < 0:
        raise _fail(line, f"{column!r} must be non-negative, got {text!r}")
    if column in {"contig_length", "proviral_length"} and value <= 0:
        raise _fail(line, f"{column!r} must be positive, got {text!r}")
    if column in {"completeness", "contamination"} and (
        value > 100 + _PERCENT_TOLERANCE
    ):
        raise _fail(
            line,
            f"{column!r} must not exceed 100 "
            f"(tolerance {_PERCENT_TOLERANCE}), got {text!r}",
        )
    return value


def _validate_header(header: tuple[str, ...]) -> None:
    if any(not column.strip() for column in header):
        raise _fail(1, "empty column name")
    if len(set(header)) != len(header):
        raise _fail(1, "duplicate column names")
    missing = [column for column in REQUIRED_COLUMNS if column not in header]
    if missing:
        raise _fail(1, "missing required columns: " + ", ".join(missing))


def _validate_row(cells: dict[str, CheckvCell], line: int) -> None:
    if not cells["contig_id"].text.strip():
        raise _fail(line, "contig_id must contain visible text")
    if cells["provirus"].text not in {"Yes", "No"}:
        raise _fail(line, "provirus must be 'Yes' or 'No'")
    if cells["checkv_quality"].text not in QUALITY_ORDER:
        raise _fail(
            line,
            f"unknown checkv_quality {cells['checkv_quality'].text!r}",
        )
    if cells["miuvig_quality"].text not in _MIUVIG_QUALITIES:
        raise _fail(
            line,
            f"unknown miuvig_quality {cells['miuvig_quality'].text!r}",
        )
    if not cells["completeness_method"].text.strip():
        raise _fail(line, "completeness_method must contain text or NA")

    length = cells["contig_length"].number
    proviral_length = cells["proviral_length"].number
    assert length is not None
    if proviral_length is not None and proviral_length > length:
        raise _fail(line, "proviral_length exceeds contig_length")
    if cells["provirus"].text == "Yes" and proviral_length is None:
        raise _fail(line, "reported provirus requires proviral_length")
    if cells["provirus"].text == "No" and proviral_length is not None:
        raise _fail(line, "proviral_length must be NA when provirus is No")

    genes = cells["gene_count"].number
    viral = cells["viral_genes"].number
    host = cells["host_genes"].number
    assert genes is not None and viral is not None and host is not None
    if viral + host > genes:
        raise _fail(line, "viral_genes plus host_genes exceeds gene_count")


def parse_checkv(text: str) -> CheckvReport:
    """Parse a quality-summary TSV, preserving trailing empty fields."""
    lines = text.splitlines()
    if not lines or not lines[0]:
        raise _fail(1, "missing TSV header")
    header = tuple(lines[0].split("\t"))
    _validate_header(header)

    rows: list[CheckvRow] = []
    identifiers: set[str] = set()
    for line_number, line in enumerate(lines[1:], start=2):
        if not line.strip():
            continue
        fields = tuple(line.split("\t"))
        if len(fields) != len(header):
            raise _fail(
                line_number,
                f"row has {len(fields)} fields, header has {len(header)}",
            )
        cells = tuple(
            CheckvCell(
                field,
                _number(field, column, line_number)
                if column in NUMERIC_COLUMNS
                else None,
            )
            for column, field in zip(header, fields, strict=True)
        )
        named = dict(zip(header, cells, strict=True))
        _validate_row(named, line_number)
        identifier = named["contig_id"].text
        if identifier in identifiers:
            raise _fail(line_number, f"duplicate contig_id {identifier!r}")
        identifiers.add(identifier)
        rows.append(CheckvRow(cells))

    return CheckvReport(header=header, rows=tuple(rows))
