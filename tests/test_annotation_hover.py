"""Coordinate semantics and bounded reported-translation hover previews."""

from Bio.Seq import Seq
from Bio.SeqFeature import (
    BeforePosition,
    CompoundLocation,
    SeqFeature,
    SimpleLocation,
    UnknownPosition,
)
from Bio.SeqRecord import SeqRecord

from coda_bio_plugin.annotation.figures import _hover
from coda_bio_plugin.annotation.model import (
    AnnotatedFeature,
    AnnotatedRecord,
)


def hover(
    feature: AnnotatedFeature,
    *,
    fuzzy: bool = False,
    part_index: int | None = None,
) -> str:
    record = AnnotatedRecord(
        1,
        SeqRecord(Seq("A" * 100), id="hover-demo.1"),
        (feature,),
    )
    return _hover(
        record,
        feature,
        "Features",
        fuzzy=fuzzy,
        part_index=part_index,
    )


def test_simple_coordinates_and_length() -> None:
    feature = AnnotatedFeature(
        1,
        SeqFeature(SimpleLocation(10, 20, strand=-1), type="CDS"),
    )
    markup = hover(feature)

    assert "Nominal span start: 11 bp" in markup
    assert "Nominal span end: 20 bp" in markup
    assert "Feature length: 10 bp (sum of parts)" in markup


def test_compound_length_is_not_bounding_span() -> None:
    feature = AnnotatedFeature(
        1,
        SeqFeature(
            CompoundLocation(
                [
                    SimpleLocation(90, 100, strand=1),
                    SimpleLocation(0, 10, strand=1),
                ]
            ),
            type="CDS",
        ),
    )
    markup = hover(feature, part_index=1)

    assert "Nominal span start: 1 bp" in markup
    assert "Nominal span end: 100 bp" in markup
    assert "Feature length: 20 bp (sum of parts)" in markup
    assert "Drawn part: 2 of 2: 1..10" in markup


def test_fuzzy_coordinates_are_explicitly_nominal() -> None:
    feature = AnnotatedFeature(
        1,
        SeqFeature(
            SimpleLocation(BeforePosition(10), 20, strand=1),
            type="CDS",
        ),
    )
    markup = hover(feature, fuzzy=True)

    assert "Nominal span start: 11 bp" in markup
    assert "fuzzy endpoint" in markup


def test_unknown_endpoints_do_not_produce_invented_length() -> None:
    feature = AnnotatedFeature(
        1,
        SeqFeature(
            SimpleLocation(UnknownPosition(), 20),
            type="misc_feature",
        ),
    )
    markup = hover(feature)

    assert "Nominal span start:" not in markup
    assert "Nominal span end:" not in markup
    assert "Feature length:" not in markup


def test_remote_coordinates_do_not_produce_local_span() -> None:
    feature = AnnotatedFeature(
        1,
        SeqFeature(
            SimpleLocation(1000, 1010, ref="OTHER.1"),
            type="misc_feature",
        ),
    )
    markup = hover(feature)

    assert "OTHER.1:1001..1010" in markup
    assert "Nominal span start:" not in markup
    assert "Feature length: 10 bp" in markup


def test_between_base_site_has_zero_length_and_no_base_span() -> None:
    feature = AnnotatedFeature(
        1,
        SeqFeature(SimpleLocation(10, 10), type="misc_feature"),
    )
    markup = hover(feature)

    assert "Location: 10^11" in markup
    assert "Feature length: 0 bp" in markup
    assert "Nominal span start:" not in markup


def test_translation_preview_is_bounded() -> None:
    translation = "M" + "A" * 219 + "TAIL"
    feature = AnnotatedFeature(
        1,
        SeqFeature(
            SimpleLocation(0, 90),
            type="CDS",
            qualifiers={"translation": [translation]},
        ),
    )
    markup = hover(feature)

    assert "Reported translation length: 224 aa" in markup
    assert "Showing first 160 of 224 characters." in markup
    assert "TAIL" not in markup
    assert translation not in markup
    assert feature.qualifier_values("translation") == (translation,)
    assert "Reported translation:<br>M" in markup


def test_multiple_and_empty_translation_values_are_retained() -> None:
    feature = AnnotatedFeature(
        1,
        SeqFeature(
            SimpleLocation(0, 10),
            type="CDS",
            qualifiers={"translation": ["M<AA>*", ""]},
        ),
    )
    markup = hover(feature)

    assert "Reported translation 1:<br>M&lt;AA&gt;*" in markup
    assert "Reported translation 2:<br>Empty supplied value" in markup
    assert "M<AA>*" not in markup


def test_missing_translation_is_not_computed() -> None:
    feature = AnnotatedFeature(
        1,
        SeqFeature(SimpleLocation(0, 90), type="CDS"),
    )

    assert "Reported translation" not in hover(feature)
