"""Circular annotation geometry built from retained local feature parts."""

import math
from dataclasses import dataclass

from .layout import DrawablePart, LinearLayout, arrow_polygon


@dataclass(frozen=True, slots=True)
class CircularTracks:
    """Concentric track geometry with stable source-feature lane positions."""

    outer_radius: float
    track_step: float

    def radius(self, lane_position: float) -> float:
        """Return the center radius of a lane."""
        return self.outer_radius - lane_position * self.track_step


def circular_tracks(layout: LinearLayout) -> CircularTracks:
    """Keep all lanes visible without allowing an inner track to collapse."""
    lane_count = max(1, layout.lane_count)
    step = min(0.14, 0.6 / lane_count)
    return CircularTracks(outer_radius=1.0, track_step=step)


def genomic_point(
    position: float,
    radius: float,
    length: int,
) -> tuple[float, float]:
    """Map genomic boundary coordinates clockwise from twelve o'clock."""
    if length <= 0:
        raise ValueError("Circular geometry requires a positive record length")

    angle = math.tau * position / length
    return radius * math.sin(angle), radius * math.cos(angle)


def _sample_edge(
    start: tuple[float, float],
    end: tuple[float, float],
    length: int,
) -> tuple[tuple[float, float], ...]:
    """Sample an edge at no more than two degrees of genomic rotation."""
    steps = max(1, math.ceil(abs(end[0] - start[0]) / length * 180))
    return tuple(
        (
            start[0] + (end[0] - start[0]) * index / steps,
            start[1] + (end[1] - start[1]) * index / steps,
        )
        for index in range(steps)
    )


def circular_polygon(
    part: DrawablePart,
    lane_position: float,
    *,
    length: int,
    tracks: CircularTracks,
    direction: int,
    head_length: float,
) -> tuple[tuple[float, ...], tuple[float, ...]]:
    """Map a bounded linear arrow onto an annular annotation track."""
    if length <= 0:
        raise ValueError("Circular geometry requires a positive record length")

    genomic_x, lane_y = arrow_polygon(
        part,
        lane_position,
        direction=direction,
        head_length=head_length,
    )
    vertices = tuple(zip(genomic_x, lane_y, strict=True))
    sampled = tuple(
        point
        for start, end in zip(vertices[:-1], vertices[1:], strict=True)
        for point in _sample_edge(start, end, length)
    ) + (vertices[-1],)

    points = tuple(
        genomic_point(position, tracks.radius(lane), length)
        for position, lane in sampled
    )
    return (
        tuple(point[0] for point in points),
        tuple(point[1] for point in points),
    )


def circular_label_angle(position: float, length: int) -> float:
    """Return a readable tangential text angle in Plotly degrees."""
    if length <= 0:
        raise ValueError("Circular geometry requires a positive record length")

    angle = (360 * position / length) % 360
    if 90 < angle <= 270:
        angle -= 180
    elif angle > 270:
        angle -= 360
    return angle
