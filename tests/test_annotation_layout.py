"""Multipart lane occupancy and bounded arrow geometry."""

from Bio.SeqFeature import CompoundLocation, SeqFeature, SimpleLocation

from coda_bio_plugin.annotation.layout import (
    DrawablePart,
    arrow_polygon,
    build_linear_layout,
)
from coda_bio_plugin.annotation.model import AnnotatedFeature


def feature(
    index: int,
    start: int,
    end: int,
    strand: int | None = 1,
) -> AnnotatedFeature:
    return AnnotatedFeature(
        index,
        SeqFeature(SimpleLocation(start, end, strand=strand), type="CDS"),
    )


def test_overlap_and_touching_intervals() -> None:
    layout = build_linear_layout(
        (
            feature(1, 0, 10),
            feature(2, 5, 15),
            feature(3, 10, 20),
        )
    )
    assert [item.lane for item in layout.features] == [0, 1, 0]
    assert layout.lane_count == 2


def test_compound_gap_does_not_reserve_whole_span() -> None:
    compound = AnnotatedFeature(
        1,
        SeqFeature(
            CompoundLocation(
                [
                    SimpleLocation(0, 10, strand=1),
                    SimpleLocation(90, 100, strand=1),
                ]
            ),
            type="CDS",
        ),
    )
    layout = build_linear_layout((compound, feature(2, 20, 30)))
    assert [item.lane for item in layout.features] == [0, 0]
    assert len(layout.features[0].parts) == 2


def test_unknown_band_is_stable_when_encountered_first() -> None:
    layout = build_linear_layout(
        (
            feature(1, 0, 10, None),
            feature(2, 0, 10),
            feature(3, 0, 10),
            feature(4, 0, 10, -1),
        )
    )
    assert [item.y for item in layout.features] == [3, 0, 1, 2]


def test_nondrawable_parts_are_counted() -> None:
    remote = AnnotatedFeature(
        1,
        SeqFeature(
            SimpleLocation(1000, 1100, ref="OTHER.1"),
            type="misc_feature",
        ),
    )
    layout = build_linear_layout((remote, feature(2, 10, 10)))
    assert not layout.features
    assert layout.remote_parts == 1
    assert layout.between_base_parts == 1


def test_arrows_remain_inside_one_base_bounds() -> None:
    part = DrawablePart(10, 11, 0, False)
    for direction in (-1, 0, 1):
        x, y = arrow_polygon(part, 0, direction=direction, head_length=100)
        assert min(x) == 10
        assert max(x) == 11
        assert x[0] == x[-1]
        assert y[0] == y[-1]
