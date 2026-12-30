"""Multipart-aware lane allocation and linear arrow polygons."""

from dataclasses import dataclass

from Bio.SeqFeature import ExactPosition, UnknownPosition

from .grouping import strand_label
from .model import AnnotatedFeature


@dataclass(frozen=True, slots=True)
class DrawablePart:
    """A locally drawable nominal half-open interval."""

    start: int
    end: int
    source_part_index: int
    fuzzy: bool


@dataclass(frozen=True, slots=True)
class PlacedFeature:
    """All drawable parts of one feature on one lane."""

    feature: AnnotatedFeature
    parts: tuple[DrawablePart, ...]
    band: str
    lane: int
    y: float
    direction: int


@dataclass(frozen=True, slots=True)
class LinearLayout:
    """Placed features and explicit omitted-geometry counts."""

    features: tuple[PlacedFeature, ...]
    lane_count: int
    remote_parts: int
    unknown_parts: int
    between_base_parts: int


def _parts(
    feature: AnnotatedFeature,
) -> tuple[tuple[DrawablePart, ...], int, int, int]:
    location = feature.source.location
    if location is None:
        return (), 0, 1, 0

    result: list[DrawablePart] = []
    remote = unknown = between = 0
    for index, part in enumerate(location.parts):
        if part.ref is not None or part.ref_db is not None:
            remote += 1
            continue
        if isinstance(part.start, UnknownPosition) or isinstance(
            part.end, UnknownPosition
        ):
            unknown += 1
            continue
        start, end = int(part.start), int(part.end)
        if start == end:
            between += 1
            continue
        result.append(
            DrawablePart(
                start,
                end,
                index,
                fuzzy=(
                    not isinstance(part.start, ExactPosition)
                    or not isinstance(part.end, ExactPosition)
                ),
            )
        )
    return tuple(result), remote, unknown, between


def _overlaps(
    parts: tuple[DrawablePart, ...],
    occupied: list[tuple[int, int]],
) -> bool:
    return any(
        part.start < end and start < part.end
        for part in parts
        for start, end in occupied
    )


def build_linear_layout(
    features: tuple[AnnotatedFeature, ...],
) -> LinearLayout:
    """Allocate stable lanes from occupied parts, independently per band."""
    bands = ("Forward", "Reverse", "Unknown", "Mixed")
    lanes: dict[str, list[list[tuple[int, int]]]] = {band: [] for band in bands}
    pending: list[tuple[AnnotatedFeature, tuple[DrawablePart, ...], str, int]] = []
    remote = unknown = between = 0

    # Source order is the deterministic tie-breaking policy.
    for feature in features:
        parts, remote_count, unknown_count, between_count = _parts(feature)
        remote += remote_count
        unknown += unknown_count
        between += between_count
        if not parts:
            continue
        band = strand_label(feature)
        band_lanes = lanes[band]
        lane = next(
            (
                index
                for index, occupied in enumerate(band_lanes)
                if not _overlaps(parts, occupied)
            ),
            len(band_lanes),
        )
        if lane == len(band_lanes):
            band_lanes.append([])
        band_lanes[lane].extend((part.start, part.end) for part in parts)
        pending.append((feature, parts, band, lane))

    offsets: dict[str, int] = {}
    offset = 0
    for band in bands:
        offsets[band] = offset
        offset += len(lanes[band])

    placed = tuple(
        PlacedFeature(
            feature,
            parts,
            band,
            lane,
            float(offsets[band] + lane),
            1 if band == "Forward" else -1 if band == "Reverse" else 0,
        )
        for feature, parts, band, lane in pending
    )
    return LinearLayout(placed, offset, remote, unknown, between)


def arrow_polygon(
    part: DrawablePart,
    y: float,
    *,
    direction: int,
    head_length: float,
) -> tuple[tuple[float, ...], tuple[float, ...]]:
    """Construct bounded geometry in genomic boundary coordinates."""
    start, end = float(part.start), float(part.end)
    bottom, top = y - 0.32, y + 0.32
    head = min(head_length, (end - start) / 2)

    x: tuple[float, ...]
    ys: tuple[float, ...]

    if direction == 1:
        x = (start, end - head, end, end - head, start, start)
        ys = (bottom, bottom, y, top, top, bottom)
    elif direction == -1:
        x = (end, start + head, start, start + head, end, end)
        ys = (bottom, bottom, y, top, top, bottom)
    else:
        x = (start, end, end, start, start)
        ys = (bottom, bottom, top, top, bottom)
    return x, ys
