"""GenBank structural verification, independent of biological quality."""

import difflib
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from workflow_coda.artifact_store import JsonValue
from workflow_coda.errors import VerificationError
from workflow_coda.plugins import ArtifactVerifier

from .genbank_parser import FORMAT, parse_genbank
from .validation import GenbankParseError

_ACCEPTED: Final[tuple[str, ...]] = (
    "min_records",
    "required_feature_types",
    "require_sequence",
)
_INTEGER: Final[re.Pattern[str]] = re.compile(r"[0-9]+")


@dataclass(frozen=True, slots=True)
class GenbankCriteria:
    """Validated verifier requirements."""

    min_records: int
    required_feature_types: tuple[str, ...]
    require_sequence: bool


def _check_keys(criteria: Mapping[str, JsonValue]) -> None:
    findings: list[str] = []
    for key in sorted(set(criteria) - set(_ACCEPTED)):
        close = difflib.get_close_matches(key, _ACCEPTED, n=1)
        hint = f" (did you mean {close[0]!r}?)" if close else ""
        findings.append(f"unknown criterion {key!r}{hint}")
    if findings:
        raise VerificationError(
            f"{FORMAT} verification: "
            + ", ".join(findings)
            + f"; accepted criteria are {_ACCEPTED!r}"
        )


def _minimum(value: JsonValue) -> int:
    if isinstance(value, str) and _INTEGER.fullmatch(value):
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise VerificationError(
            f"{FORMAT} verification: 'min_records' must be a "
            f"strictly positive integer, got {value!r}"
        )
    return value


def _required_types(value: JsonValue) -> tuple[str, ...]:
    if isinstance(value, str):
        values: list[JsonValue] = [] if value == "" else list(value.split(","))
    elif isinstance(value, list):
        values = value
    else:
        raise VerificationError(
            f"{FORMAT} verification: 'required_feature_types' must be "
            "a list of strings or a comma-separated string"
        )

    result: list[str] = []
    for item in values:
        if not isinstance(item, str) or not item.strip():
            raise VerificationError(
                f"{FORMAT} verification: required feature types must "
                f"have nonempty names, got {item!r}"
            )
        name = item.strip()
        if name in result:
            raise VerificationError(
                f"{FORMAT} verification: duplicate required feature type {name!r}"
            )
        result.append(name)
    return tuple(result)


def _sequence_requirement(value: JsonValue) -> bool:
    if isinstance(value, bool):
        return value
    if value == "true":
        return True
    if value == "false":
        return False
    raise VerificationError(
        f"{FORMAT} verification: 'require_sequence' must be a boolean "
        f"or 'true'/'false', got {value!r}"
    )


def _criteria(criteria: Mapping[str, JsonValue]) -> GenbankCriteria:
    _check_keys(criteria)
    return GenbankCriteria(
        min_records=_minimum(criteria.get("min_records", 1)),
        required_feature_types=_required_types(
            criteria.get("required_feature_types", [])
        ),
        require_sequence=_sequence_requirement(criteria.get("require_sequence", False)),
    )


def verify_genbank(
    data: bytes,
    criteria: Mapping[str, JsonValue],
) -> dict[str, JsonValue]:
    """Validate complete GenBank bytes and explicit per-record requirements."""
    spec = _criteria(criteria)

    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise VerificationError(f"{FORMAT} verification: invalid UTF-8: {exc}") from exc

    try:
        collection = parse_genbank(text)
    except GenbankParseError as exc:
        raise VerificationError(f"{FORMAT} verification: {exc}") from exc

    if len(collection.records) < spec.min_records:
        raise VerificationError(
            f"{FORMAT} verification: requires at least "
            f"{spec.min_records} records, got {len(collection.records)}"
        )

    record_metadata: list[JsonValue] = []
    for record in collection.records:
        counts = record.feature_counts
        missing = [name for name in spec.required_feature_types if counts[name] == 0]
        if missing:
            raise VerificationError(
                f"{FORMAT} verification: record {record.id!r} is missing "
                f"required feature types: {', '.join(missing)}"
            )
        if spec.require_sequence and not record.sequence_available:
            raise VerificationError(
                f"{FORMAT} verification: record {record.id!r} "
                "does not have fully defined sequence content"
            )

        feature_counts: dict[str, JsonValue] = {
            name: count for name, count in counts.items()
        }
        record_metadata.append(
            {
                "record_id": record.id,
                "length": record.length,
                "topology": record.topology,
                "sequence_available": record.sequence_available,
                "feature_count": len(record.features),
                "feature_counts": feature_counts,
            }
        )

    diagnostics: list[JsonValue] = [
        {
            "record_index": diagnostic.record_index,
            "message": diagnostic.message,
        }
        for diagnostic in collection.diagnostics
    ]
    required: list[JsonValue] = list(spec.required_feature_types)

    return {
        "format": FORMAT,
        "status": "ok",
        "record_count": len(collection.records),
        "records": record_metadata,
        "diagnostics": diagnostics,
        "min_records_checked": spec.min_records,
        "required_feature_types_checked": required,
        "require_sequence_checked": spec.require_sequence,
    }


GENBANK_VERIFIER: Final[ArtifactVerifier] = ArtifactVerifier(
    format=FORMAT,
    verify=verify_genbank,
)
