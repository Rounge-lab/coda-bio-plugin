"""Artifact verifiers for independently registered QUAST TSV inputs."""

import difflib
from collections.abc import Mapping
from typing import Final

from workflow_coda.artifact_store import JsonValue
from workflow_coda.errors import VerificationError
from workflow_coda.plugins import ArtifactVerifier

from .parser import (
    SUMMARY_FORMAT,
    SUMMARY_METRICS,
    QuastParseError,
    parse_quast,
)


def _check_keys(
    criteria: Mapping[str, JsonValue],
    accepted: tuple[str, ...],
    format: str,
) -> None:
    findings = []
    for key in sorted(criteria):
        if key in accepted:
            continue
        close = difflib.get_close_matches(key, accepted, n=1)
        hint = f" (did you mean {close[0]!r}?)" if close else ""
        findings.append(f"unknown criterion {key!r}{hint}")
    if findings:
        raise VerificationError(
            f"{format} verification: "
            + ", ".join(findings)
            + " — accepted criteria: "
            + ", ".join(repr(key) for key in accepted)
        )


def _required_metrics(criteria: Mapping[str, JsonValue], format: str) -> list[str]:
    value = criteria.get("required_metrics", [])
    if isinstance(value, str):
        names = [] if not value.strip() else [part.strip() for part in value.split(",")]
    elif isinstance(value, list) and all(isinstance(item, str) for item in value):
        names = [item.strip() for item in value if isinstance(item, str)]
    else:
        raise VerificationError(
            f"{format} verification: 'required_metrics' must be a list of "
            f"metric labels or a comma-separated string, got {value!r}"
        )

    seen: set[str] = set()
    for name in names:
        if not name:
            raise VerificationError(
                f"{format} verification: 'required_metrics' contains an empty name"
            )
        if name in seen:
            raise VerificationError(
                f"{format} verification: 'required_metrics' names {name!r} twice"
            )
        seen.add(name)
    return names


def _verify(
    data: bytes,
    criteria: Mapping[str, JsonValue],
    *,
    format: str,
) -> dict[str, JsonValue]:
    summary = format == SUMMARY_FORMAT
    _check_keys(criteria, ("metric",) if summary else ("required_metrics",), format)

    metric: str | None = None
    required: list[str] = []
    if summary:
        value = criteria.get("metric")
        if not isinstance(value, str) or value not in SUMMARY_METRICS:
            raise VerificationError(
                f"{format} verification: 'metric' is required and must be one of: "
                + ", ".join(repr(name) for name in SUMMARY_METRICS)
            )
        metric = value
    else:
        required = _required_metrics(criteria, format)

    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise VerificationError(f"{format} verification: invalid UTF-8: {exc}") from exc

    try:
        report = parse_quast(text, format=format, metric=metric)
    except QuastParseError as exc:
        raise VerificationError(f"{format} verification: {exc}") from exc

    missing = [name for name in required if report.find_row(name) is None]
    if missing:
        raise VerificationError(
            f"{format} verification: required metrics missing: "
            + ", ".join(repr(name) for name in missing)
        )

    checked: list[JsonValue] = list(required)
    record: dict[str, JsonValue] = {
        "format": format,
        "status": "ok",
        "assembly_count": len(report.assemblies),
        "row_count": len(report.rows),
    }
    if summary:
        record["metric"] = metric
    else:
        record["required_metrics_checked"] = checked
    return record


def verify_quast_report(
    data: bytes, criteria: Mapping[str, JsonValue]
) -> dict[str, JsonValue]:
    """Verify a main QUAST report."""
    return _verify(data, criteria, format="bio.quast_report")


def verify_quast_misassemblies_report(
    data: bytes, criteria: Mapping[str, JsonValue]
) -> dict[str, JsonValue]:
    """Verify a detailed QUAST misassemblies report."""
    return _verify(data, criteria, format="bio.quast_misassemblies_report")


def verify_quast_unaligned_report(
    data: bytes, criteria: Mapping[str, JsonValue]
) -> dict[str, JsonValue]:
    """Verify a detailed QUAST unaligned report."""
    return _verify(data, criteria, format="bio.quast_unaligned_report")


def verify_quast_summary(
    data: bytes, criteria: Mapping[str, JsonValue]
) -> dict[str, JsonValue]:
    """Verify an explicitly identified reference summary matrix."""
    return _verify(data, criteria, format=SUMMARY_FORMAT)


QUAST_VERIFIERS: Final[tuple[ArtifactVerifier, ...]] = (
    ArtifactVerifier(format="bio.quast_report", verify=verify_quast_report),
    ArtifactVerifier(
        format="bio.quast_misassemblies_report",
        verify=verify_quast_misassemblies_report,
    ),
    ArtifactVerifier(
        format="bio.quast_unaligned_report",
        verify=verify_quast_unaligned_report,
    ),
    ArtifactVerifier(format=SUMMARY_FORMAT, verify=verify_quast_summary),
)
