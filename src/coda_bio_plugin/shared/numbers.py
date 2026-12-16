"""Presentation-only rounding for table values."""

import re
from decimal import Decimal

_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_INTEGER = re.compile(r"[+-]?[0-9]+")


def format_table_value(text: str, round_digits: int | None) -> str:
    """Round numeric text, preserving integers and non-numeric text.

    Disabled rounding preserves the original string exactly. Decimal
    formatting avoids introducing binary-float conversion artifacts.
    """
    if round_digits is None:
        return text

    stripped = text.strip()
    if not _NUMBER.fullmatch(stripped) or _INTEGER.fullmatch(stripped):
        return text

    value = Decimal(stripped)
    formatted = format(value, f".{round_digits}f")

    # Avoid displaying negative zero after rounding.
    if value.is_signed() and Decimal(formatted).is_zero():
        formatted = formatted.removeprefix("-")

    return formatted
