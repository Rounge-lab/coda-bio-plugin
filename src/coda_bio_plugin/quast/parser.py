"""Parse independently supplied QUAST 5.2 report and summary TSVs."""

import csv
import io
import math
import re
from dataclasses import dataclass
from typing import Final, Literal

MetricKind = Literal["integer", "number", "percentage", "unaligned"]

REPORT_FORMATS: Final[frozenset[str]] = frozenset(
    {
        "bio.quast_report",
        "bio.quast_misassemblies_report",
        "bio.quast_unaligned_report",
    }
)
SUMMARY_FORMAT: Final[str] = "bio.quast_summary"
FORMATS: Final[frozenset[str]] = REPORT_FORMATS | {SUMMARY_FORMAT}

# Metric identity is supplied explicitly for reference-by-assembly matrices.
SUMMARY_METRICS: Final[dict[str, MetricKind]] = {
    "genome_fraction": "percentage",
    "nga50": "integer",
    "misassemblies": "integer",
    "mismatches_per_100_kbp": "number",
}

_PERCENTAGES: Final[frozenset[str]] = frozenset(
    {"GC (%)", "Reference GC (%)", "Genome fraction (%)"}
)
_NUMBERS: Final[frozenset[str]] = frozenset(
    {
        "Duplication ratio",
        "auN",
        "auNG",
        "auNA",
        "auNGA",
    }
)
_INTEGERS: Final[frozenset[str]] = frozenset(
    {
        "Largest contig",
        "Total length",
        "Reference length",
        "Misassembled contigs length",
        "Unaligned length",
        "Fully unaligned length",
        "Partially unaligned length",
        "Indels length",
        "Largest alignment",
        "Total aligned length",
    }
)
_COUNT_METRICS: Final[frozenset[str]] = frozenset(
    {
        "# contigs",
        "# misassemblies",
        "# contig misassemblies",
        "# c. relocations",
        "# c. translocations",
        "# c. inversions",
        "# c. interspecies translocations",
        "# scaffold misassemblies",
        "# s. relocations",
        "# s. translocations",
        "# s. inversions",
        "# s. interspecies translocations",
        "# misassembled contigs",
        "# possibly misassembled contigs",
        "# possible misassemblies",
        "# local misassemblies",
        "# scaffold gap ext. mis.",
        "# scaffold gap loc. mis.",
        "# unaligned mis. contigs",
        "# fully unaligned contigs",
        "# partially unaligned contigs",
        "# mismatches",
        "# indels",
        "# indels (<= 5 bp)",
        "# indels (> 5 bp)",
        "# N's",
    }
)
_RATE_METRICS: Final[frozenset[str]] = frozenset(
    {
        "# N's per 100 kbp",
        "# mismatches per 100 kbp",
        "# indels per 100 kbp",
    }
)
_THRESHOLD: Final[re.Pattern[str]] = re.compile(
    r"(# contigs|Total length) [(]>= [0-9]+ bp[)]"
)
_CONTIGUITY: Final[re.Pattern[str]] = re.compile(r"(?:N|NG|NA|NGA|L|LG|LA|LGA)([0-9]+)")
_UNALIGNED: Final[re.Pattern[str]] = re.compile(r"([0-9]+)\s*\+\s*([0-9]+)\s+part")
_INTEGER: Final[re.Pattern[str]] = re.compile(r"[0-9]+")


class QuastParseError(ValueError):
    """Unsupported or invalid QUAST TSV data."""


@dataclass(frozen=True, slots=True)
class UnalignedCounts:
    """Producer-reported fully and partially unaligned contig counts."""

    fully: int
    partially: int


@dataclass(frozen=True, slots=True)
class QuastCell:
    """Original cell text and its optional validated value."""

    text: str
    value: int | float | UnalignedCounts | None

    @property
    def unavailable(self) -> bool:
        """Whether the producer explicitly reported an unavailable value."""
        return self.text.strip() == "-"


@dataclass(frozen=True, slots=True)
class QuastRow:
    """A metric row, or a reference row in a summary matrix."""

    label: str
    cells: tuple[QuastCell, ...]

    @property
    def key(self) -> str:
        """Lookup identity without producer indentation."""
        return self.label.strip()


@dataclass(frozen=True, slots=True)
class QuastReport:
    """A validated report preserving producer assembly and row ordering."""

    format: str
    assemblies: tuple[str, ...]
    rows: tuple[QuastRow, ...]
    metric: str | None = None

    def find_row(self, label: str) -> QuastRow | None:
        """Find a row by normalized label; absence is not a reported null."""
        key = label.strip()
        return next((row for row in self.rows if row.key == key), None)


def metric_kind(label: str) -> MetricKind | None:
    """Return the validation policy for a recognized report metric."""
    key = label.strip()
    if key == "# unaligned contigs":
        return "unaligned"
    if key in _PERCENTAGES:
        return "percentage"
    if key in _NUMBERS or key in _RATE_METRICS:
        return "number"
    if key in _INTEGERS or key in _COUNT_METRICS or _THRESHOLD.fullmatch(key):
        return "integer"
    match = _CONTIGUITY.fullmatch(key)
    if match is not None and 1 <= int(match.group(1)) <= 100:
        return "integer"
    return None


def _cell(text: str, kind: MetricKind | None, location: str) -> QuastCell:
    token = text.strip()
    if not token:
        raise QuastParseError(f"{location}: empty cell; use '-' for unavailable data")
    if token == "-" or kind is None:
        return QuastCell(text, None)

    if kind == "unaligned":
        match = _UNALIGNED.fullmatch(token)
        if match is None:
            raise QuastParseError(
                f"{location}: expected 'FULL + PARTIAL part', got {text!r}"
            )
        return QuastCell(
            text,
            UnalignedCounts(int(match.group(1)), int(match.group(2))),
        )

    if kind == "integer":
        if _INTEGER.fullmatch(token) is None:
            raise QuastParseError(
                f"{location}: must be a non-negative integer, got {text!r}"
            )
        return QuastCell(text, int(token))

    try:
        number = float(token)
    except ValueError as exc:
        raise QuastParseError(f"{location}: must be numeric, got {text!r}") from exc
    if not math.isfinite(number):
        raise QuastParseError(f"{location}: must be finite, got {text!r}")
    if number < 0:
        raise QuastParseError(f"{location}: must be non-negative, got {text!r}")
    if kind == "percentage" and number > 100:
        raise QuastParseError(f"{location}: must be at most 100, got {text!r}")
    return QuastCell(text, number)


def _records(text: str) -> list[list[str]]:
    if "\x00" in text:
        raise QuastParseError("NUL characters are not supported")
    try:
        # QUAST TSV cells are literal, not CSV-quoted fields.
        reader = csv.reader(
            io.StringIO(text),
            delimiter="\t",
            quoting=csv.QUOTE_NONE,
            strict=True,
        )
        records = list(reader)
    except csv.Error as exc:
        raise QuastParseError(f"invalid TSV: {exc}") from exc

    # Permit producer trailing blank lines, not holes within the table.
    while records and not records[-1]:
        records.pop()
    if not records:
        raise QuastParseError("report is empty")
    return records


def _assemblies(header: list[str], expected: str) -> tuple[str, ...]:
    if len(header) < 2 or header[0] != expected:
        raise QuastParseError(
            f"header must begin with {expected!r} and contain assembly columns"
        )
    assemblies = tuple(header[1:])
    seen: set[str] = set()
    for name in assemblies:
        key = name.strip()
        if not key:
            raise QuastParseError("header contains an empty assembly name")
        if key in seen:
            raise QuastParseError(f"duplicate assembly name {name!r}")
        seen.add(key)
    return assemblies


def parse_quast(
    text: str,
    *,
    format: str = "bio.quast_report",
    metric: str | None = None,
) -> QuastReport:
    """Parse a report or explicitly identified reference summary matrix.

    Header-only tables are valid structural data. Completeness requirements
    belong to verifier criteria and component-specific availability checks.
    """
    if format not in FORMATS:
        raise QuastParseError(f"unsupported format {format!r}")
    summary = format == SUMMARY_FORMAT
    if summary:
        if metric not in SUMMARY_METRICS:
            raise QuastParseError(
                "summary metric must be one of: "
                + ", ".join(repr(name) for name in SUMMARY_METRICS)
            )
    elif metric is not None:
        raise QuastParseError("'metric' is only supported for summary matrices")

    records = _records(text)
    assemblies = _assemblies(records[0], "Assemblies" if summary else "Assembly")
    rows: list[QuastRow] = []
    seen: set[str] = set()
    for line, record in enumerate(records[1:], start=2):
        if len(record) != len(assemblies) + 1:
            raise QuastParseError(
                f"line {line}: expected {len(assemblies) + 1} cells, got {len(record)}"
            )
        label = record[0]
        key = label.strip()
        if not key:
            raise QuastParseError(f"line {line}: empty row label")
        if key in seen:
            raise QuastParseError(f"line {line}: duplicate row label {label!r}")
        seen.add(key)
        kind = (
            SUMMARY_METRICS[metric]
            if summary and metric is not None
            else metric_kind(key)
        )
        cells = tuple(
            _cell(
                value,
                kind,
                f"line {line}, row {label!r}, assembly {assembly!r}",
            )
            for assembly, value in zip(assemblies, record[1:], strict=True)
        )
        rows.append(QuastRow(label, cells))
    return QuastReport(format, assemblies, tuple(rows), metric)
