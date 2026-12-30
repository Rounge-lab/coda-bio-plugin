"""Read complete GenBank artifacts through Biopython."""

import warnings
from io import StringIO
from typing import Final

from Bio import BiopythonParserWarning, SeqIO
from Bio.SeqRecord import SeqRecord

from .model import (
    AnnotatedFeature,
    AnnotatedRecord,
    AnnotationCollection,
    AnnotationDiagnostic,
)
from .validation import GenbankParseError, validate_collection

FORMAT: Final[str] = "bio.genbank"


def _record_blocks(text: str) -> tuple[str, ...]:
    """Require complete record framing and reject ignored outside content."""
    blocks: list[str] = []
    current: list[str] | None = None

    for line_number, line in enumerate(text.splitlines(), start=1):
        if line.startswith("LOCUS "):
            if current is not None:
                raise GenbankParseError(
                    f"line {line_number}: new LOCUS before previous record "
                    "terminator '//'"
                )
            current = [line]
            continue

        if current is None:
            if line.strip():
                raise GenbankParseError(
                    f"line {line_number}: unexpected content outside a GenBank record"
                )
            continue

        current.append(line)
        if line.strip() == "//":
            blocks.append("\n".join(current) + "\n")
            current = None

    if current is not None:
        raise GenbankParseError("truncated record: missing terminator '//'")
    if not blocks:
        raise GenbankParseError("no GenBank records were found")
    return tuple(blocks)


def _parse_record(
    block: str,
    record_index: int,
) -> tuple[SeqRecord, tuple[AnnotationDiagnostic, ...]]:
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always", BiopythonParserWarning)
        try:
            records = list(SeqIO.parse(StringIO(block), "genbank"))
        except (ValueError, TypeError, IndexError, AssertionError) as exc:
            raise GenbankParseError(
                f"record {record_index}: cannot parse GenBank: {exc}"
            ) from exc

    if len(records) != 1:
        raise GenbankParseError(
            f"record {record_index}: expected one parsed record, got {len(records)}"
        )

    diagnostics = tuple(
        AnnotationDiagnostic(
            message=str(item.message),
            record_index=record_index,
        )
        for item in captured
        if issubclass(item.category, BiopythonParserWarning)
    )
    return records[0], diagnostics


def parse_genbank(text: str) -> AnnotationCollection:
    """Parse every record and apply shared structural validation.

    Record and feature indices are one-based source-order identifiers.
    Biopython locations and qualifiers are retained without flattening.
    """
    records: list[AnnotatedRecord] = []
    diagnostics: list[AnnotationDiagnostic] = []

    for index, block in enumerate(_record_blocks(text), start=1):
        source, notices = _parse_record(block, index)
        features = tuple(
            AnnotatedFeature(source_index=feature_index, source=feature)
            for feature_index, feature in enumerate(source.features, start=1)
        )
        records.append(
            AnnotatedRecord(
                source_index=index,
                source=source,
                features=features,
            )
        )
        diagnostics.extend(notices)

    collection = AnnotationCollection(
        records=tuple(records),
        diagnostics=tuple(diagnostics),
    )
    validate_collection(collection)
    return collection
