"""Structural verification, independent of CheckV biological quality."""

import difflib
import re
from collections.abc import Mapping
from typing import Final

from workflow_coda.artifact_store import JsonValue
from workflow_coda.errors import VerificationError
from workflow_coda.plugins import ArtifactVerifier

from .parser import (
    FORMAT,
    REQUIRED_COLUMNS,
    CheckvParseError,
    parse_checkv,
)

_INTEGER: Final[re.Pattern[str]] = re.compile(r"[0-9]+")


def _min_rows(criteria: Mapping[str, JsonValue]) -> int:
    unknown = sorted(key for key in criteria if key != "min_rows")
    if unknown:
        findings = []
        for key in unknown:
            close = difflib.get_close_matches(key, ["min_rows"], n=1)
            hint = f" (did you mean {close[0]!r}?)" if close else ""
            findings.append(f"unknown criterion {key!r}{hint}")
        raise VerificationError(
            f"{FORMAT} verification: "
            + ", ".join(findings)
            + " — the accepted criterion is 'min_rows'"
        )

    value = criteria.get("min_rows", 0)
    if isinstance(value, str) and _INTEGER.fullmatch(value):
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise VerificationError(
            f"{FORMAT} verification: 'min_rows' must be a "
            f"non-negative integer, got {value!r}"
        )
    return value


def verify_checkv(
    data: bytes, criteria: Mapping[str, JsonValue]
) -> dict[str, JsonValue]:
    """Validate quality-summary bytes and return a JSON-compatible record."""
    minimum = _min_rows(criteria)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise VerificationError(f"{FORMAT} verification: invalid UTF-8: {exc}") from exc
    try:
        report = parse_checkv(text)
    except CheckvParseError as exc:
        raise VerificationError(f"{FORMAT} verification: {exc}") from exc

    if len(report.rows) < minimum:
        raise VerificationError(
            f"{FORMAT} verification: requires at least {minimum} rows, "
            f"got {len(report.rows)}"
        )

    additional: list[JsonValue] = [
        column for column in report.header if column not in REQUIRED_COLUMNS
    ]
    return {
        "format": FORMAT,
        "status": "ok",
        "row_count": len(report.rows),
        "min_rows_checked": minimum,
        "completeness_available_count": sum(
            report.cell(row, "completeness").number is not None for row in report.rows
        ),
        "warning_row_count": sum(
            bool(report.cell(row, "warnings").text.strip()) for row in report.rows
        ),
        "additional_columns": additional,
    }


CHECKV_VERIFIER: Final[ArtifactVerifier] = ArtifactVerifier(
    format=FORMAT,
    verify=verify_checkv,
)
