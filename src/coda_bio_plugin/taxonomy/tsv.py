"""Shared metadata grammar for plugin-owned taxonomy TSV formats.

Only the leading metadata block is consumed here. The TSV body is
preserved verbatim for csv.reader, including quoted multiline fields.
"""

import io
from collections.abc import Callable
from typing import Protocol

_REQUIRED_METADATA = frozenset(
    {
        "schema_version",
        "ranks",
        "units",
        "denominator",
        "completeness",
    }
)

type ErrorFactory = Callable[[str], ValueError]


class TsvReader(Protocol):
    """The iterator interface used from csv.reader."""

    @property
    def line_num(self) -> int: ...

    def __iter__(self) -> TsvReader: ...

    def __next__(self) -> list[str]: ...


def _metadata_entry(
    line: str,
    line_number: int,
    metadata: dict[str, str],
    error: ErrorFactory,
) -> None:
    content = line[1:].strip()
    if "=" not in content:
        raise error(f"line {line_number}: metadata must use '# key=value'")

    key, value = (part.strip() for part in content.split("=", 1))

    if key not in _REQUIRED_METADATA:
        raise error(f"line {line_number}: unknown metadata key {key!r}")
    if key in metadata:
        raise error(f"line {line_number}: duplicate metadata key {key!r}")
    if not value:
        raise error(f"line {line_number}: empty metadata value for {key!r}")

    metadata[key] = value


def parse_metadata(
    text: str,
    *,
    error: ErrorFactory,
) -> tuple[dict[str, str], str, int]:
    """Return metadata, unchanged TSV body, and metadata line count.

    The first line not starting with '#' begins the TSV body. Blank
    lines are not skipped. Metadata keys and values are trimmed.

    Ordinary LF, CRLF, and CR line endings are accepted without
    rewriting the returned body.
    """
    stream = io.StringIO(text, newline="")
    metadata: dict[str, str] = {}
    offset = 0

    while True:
        body_start = stream.tell()
        line = stream.readline()
        if not line or not line.startswith("#"):
            break

        offset += 1
        _metadata_entry(line, offset, metadata, error)

    missing = sorted(_REQUIRED_METADATA - metadata.keys())
    if missing:
        raise error(f"missing required metadata: {', '.join(missing)}")

    if metadata["schema_version"] != "1.0":
        raise error(
            f"unsupported schema_version {metadata['schema_version']!r}; expected '1.0'"
        )

    return metadata, text[body_start:], offset
