"""Human-readable one-based annotation locations."""

import re

from Bio.SeqFeature import SimpleLocation, UnknownPosition

from .model import AnnotatedFeature

_NUMBERS = re.compile(r"\d+")


def _endpoint(position: object, *, offset: int) -> str:
    """Shift position notation without discarding fuzzy endpoint syntax."""
    if isinstance(position, UnknownPosition):
        return "?"
    return _NUMBERS.sub(
        lambda match: str(int(match.group()) + offset),
        str(position),
    )


def _part_text(part: SimpleLocation, record_length: int) -> str:
    start = _endpoint(part.start, offset=1)
    end = _endpoint(part.end, offset=0)

    if (
        not isinstance(part.start, UnknownPosition)
        and not isinstance(part.end, UnknownPosition)
        and int(part.start) == int(part.end)
    ):
        boundary = int(part.start)
        right = 1 if boundary == record_length and part.ref is None else boundary + 1
        text = f"{boundary}^{right}"
    elif start == end:
        text = start
    else:
        text = f"{start}..{end}"

    if part.ref is not None:
        reference = f"{part.ref_db}:{part.ref}" if part.ref_db is not None else part.ref
        text = f"{reference}:{text}"
    if part.strand == -1:
        text = f"complement({text})"
    return text


def format_location(feature: AnnotatedFeature, record_length: int) -> str:
    """Display retained parts using one-based GenBank-style notation."""
    location = feature.source.location
    if location is None:
        return "Uninterpretable"

    parts = tuple(_part_text(part, record_length) for part in location.parts)
    operator = getattr(location, "operator", None)
    if operator is not None:
        return f"{operator}({','.join(parts)})"
    return parts[0]
