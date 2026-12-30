"""Circular coordinate direction, annular sampling, and track bounds."""

import math

import pytest

from coda_bio_plugin.annotation.circular import (
    CircularTracks,
    circular_label_angle,
    circular_polygon,
    circular_tracks,
    genomic_point,
)
from coda_bio_plugin.annotation.layout import DrawablePart, LinearLayout


def test_genomic_coordinates_increase_clockwise() -> None:
    assert genomic_point(0, 1, 100) == pytest.approx((0, 1))
    assert genomic_point(25, 1, 100) == pytest.approx((1, 0))
    assert genomic_point(50, 1, 100) == pytest.approx((0, -1))
    assert genomic_point(75, 1, 100) == pytest.approx((-1, 0))
    assert genomic_point(100, 1, 100) == pytest.approx((0, 1))


def test_polygon_is_closed_and_edges_follow_arcs() -> None:
    tracks = CircularTracks(outer_radius=1, track_step=0.1)
    x, y = circular_polygon(
        DrawablePart(0, 25, 0, False),
        0,
        length=100,
        tracks=tracks,
        direction=0,
        head_length=1,
    )

    assert (x[0], y[0]) == pytest.approx((x[-1], y[-1]))
    assert len(x) > 20

    # Sampled edges stay on the track boundaries rather than cutting chords.
    radii = [math.hypot(px, py) for px, py in zip(x, y, strict=True)]
    assert min(radii) >= 0.968 - 1e-10
    assert max(radii) <= 1.032 + 1e-10


@pytest.mark.parametrize("direction", [-1, 0, 1])
def test_origin_adjacent_one_base_feature_remains_bounded(
    direction: int,
) -> None:
    tracks = CircularTracks(outer_radius=1, track_step=0.1)
    x, y = circular_polygon(
        DrawablePart(99, 100, 0, False),
        0,
        length=100,
        tracks=tracks,
        direction=direction,
        head_length=100,
    )

    assert len(x) == len(y)
    assert all(math.isfinite(value) for value in (*x, *y))
    assert all(px <= 1e-10 for px in x)
    assert all(py > 0 for py in y)


def test_many_lanes_keep_positive_inner_radius() -> None:
    layout = LinearLayout(
        features=(),
        lane_count=100,
        remote_parts=0,
        unknown_parts=0,
        between_base_parts=0,
    )
    tracks = circular_tracks(layout)

    assert tracks.radius(99 + 0.32) > 0.39
    assert tracks.radius(0) == 1


@pytest.mark.parametrize(
    ("position", "expected"),
    [(0, 0), (25, 90), (50, 0), (75, 90), (90, -36)],
)
def test_label_angles_remain_readable(
    position: int,
    expected: float,
) -> None:
    assert circular_label_angle(position, 100) == pytest.approx(expected)


def test_invalid_record_length() -> None:
    with pytest.raises(ValueError, match="positive record length"):
        genomic_point(0, 1, 0)
