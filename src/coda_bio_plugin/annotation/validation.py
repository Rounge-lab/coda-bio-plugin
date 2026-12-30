"""Structural checks shared by GenBank verification and rendering."""

from Bio.SeqFeature import UnknownPosition

from .model import AnnotatedFeature, AnnotatedRecord, AnnotationCollection


class GenbankParseError(ValueError):
    """The artifact does not satisfy the supported GenBank contract."""


def _validate_feature(
    record: AnnotatedRecord,
    feature: AnnotatedFeature,
) -> None:
    subject = f"record {record.id!r}, feature {feature.source_index} ({feature.type!r})"
    location = feature.source.location
    if location is None:
        raise GenbankParseError(f"{subject}: missing or uninterpretable location")

    operator = getattr(location, "operator", None)
    if operator not in (None, "join", "order"):
        raise GenbankParseError(
            f"{subject}: unsupported location operator {operator!r}"
        )

    for part in location.parts:
        if part.strand not in (None, -1, 0, 1):
            raise GenbankParseError(f"{subject}: invalid strand {part.strand!r}")

        # Remote parts belong to another sequence coordinate system.
        if part.ref is not None or part.ref_db is not None:
            continue

        if isinstance(part.start, UnknownPosition) or isinstance(
            part.end, UnknownPosition
        ):
            continue

        start = int(part.start)
        end = int(part.end)
        # Equal endpoints can represent a between-base site.
        if not 0 <= start <= end <= record.length:
            raise GenbankParseError(
                f"{subject}: local location [{start}, {end}) is outside "
                f"record bounds [0, {record.length})"
            )

    for key, values in feature.source.qualifiers.items():
        if not isinstance(key, str) or not key:
            raise GenbankParseError(f"{subject}: invalid qualifier key {key!r}")
        if not isinstance(values, list) or any(
            not isinstance(value, str) for value in values
        ):
            raise GenbankParseError(
                f"{subject}: qualifier {key!r} must contain a list of strings"
            )


def validate_collection(collection: AnnotationCollection) -> None:
    """Validate source structure without assessing annotation quality."""
    if not collection.records:
        raise GenbankParseError("no GenBank records were found")

    identities: set[str] = set()
    for record in collection.records:
        if not record.id.strip() or record.id == "<unknown id>":
            raise GenbankParseError(
                f"record {record.source_index}: missing usable record ID"
            )
        if record.id in identities:
            raise GenbankParseError(f"duplicate record ID {record.id!r}")
        identities.add(record.id)

        if record.length <= 0:
            raise GenbankParseError(
                f"record {record.id!r}: length must be strictly positive"
            )

        for feature in record.features:
            _validate_feature(record, feature)
