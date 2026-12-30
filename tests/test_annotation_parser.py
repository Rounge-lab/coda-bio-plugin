"""GenBank source preservation and structural validation."""

from io import StringIO

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import (
    BeforePosition,
    CompoundLocation,
    SeqFeature,
    SimpleLocation,
)
from Bio.SeqRecord import SeqRecord

from coda_bio_plugin.annotation.genbank_parser import parse_genbank
from coda_bio_plugin.annotation.validation import GenbankParseError


def genbank(
    *,
    record_id: str = "demo.1",
    sequence: Seq | None = None,
    features: tuple[SeqFeature, ...] = (),
) -> str:
    record = SeqRecord(
        Seq("A" * 100) if sequence is None else sequence,
        id=record_id,
        name=record_id.split(".")[0],
        description="Synthetic annotation record",
    )
    record.annotations["molecule_type"] = "DNA"
    record.annotations["topology"] = "circular"
    record.features = list(features)
    output = StringIO()
    SeqIO.write(record, output, "genbank")
    return output.getvalue()


def test_multiple_records_preserve_source_order() -> None:
    collection = parse_genbank(
        genbank(record_id="first.1") + genbank(record_id="second.1")
    )
    assert [record.id for record in collection.records] == [
        "first.1",
        "second.1",
    ]
    assert [record.source_index for record in collection.records] == [1, 2]
    assert collection.records[0].length == 100
    assert collection.records[0].topology == "circular"


def test_compound_fuzzy_and_qualifier_semantics_are_retained() -> None:
    location = CompoundLocation(
        [
            SimpleLocation(90, 100, strand=1),
            SimpleLocation(BeforePosition(0), 10, strand=1),
        ],
        operator="join",
    )
    text = genbank(
        features=(
            SeqFeature(
                location,
                type="CDS",
                qualifiers={
                    "product": ["first product", "second product"],
                    "pseudo": [""],
                },
            ),
        )
    )
    record = parse_genbank(text).records[0]
    feature = record.features[0]

    assert feature.source_index == 1
    assert record.feature_counts["CDS"] == 1
    assert feature.qualifier_values("product") == (
        "first product",
        "second product",
    )
    assert feature.qualifier_values("pseudo") == ("",)
    parsed_location = feature.source.location
    assert isinstance(parsed_location, CompoundLocation)
    assert parsed_location.operator == "join"
    assert len(parsed_location.parts) == 2
    assert isinstance(parsed_location.parts[1].start, BeforePosition)


def test_undefined_sequence_can_retain_annotations() -> None:
    text = genbank(
        sequence=Seq(None, length=100),
        features=(SeqFeature(SimpleLocation(10, 20), type="CDS"),),
    )
    record = parse_genbank(text).records[0]
    assert record.length == 100
    assert not record.sequence_available
    assert record.feature_counts["CDS"] == 1


def test_remote_location_is_not_checked_against_local_length() -> None:
    text = genbank(
        features=(
            SeqFeature(
                SimpleLocation(1000, 1100, ref="OTHER.1"),
                type="misc_feature",
            ),
        )
    )
    feature = parse_genbank(text).records[0].features[0]
    assert feature.source.location is not None
    assert feature.source.location.parts[0].ref == "OTHER.1"


def test_between_base_location_is_retained() -> None:
    text = genbank(features=(SeqFeature(SimpleLocation(10, 10), type="misc_feature"),))
    feature = parse_genbank(text).records[0].features[0]
    assert feature.source.location is not None
    assert int(feature.source.location.start) == 10
    assert int(feature.source.location.end) == 10


@pytest.mark.parametrize("text", ["", "\n\n", "not GenBank\n"])
def test_invalid_input(text: str) -> None:
    with pytest.raises(GenbankParseError):
        parse_genbank(text)


def test_missing_terminator_is_rejected() -> None:
    text = genbank().rsplit("//", maxsplit=1)[0]
    with pytest.raises(GenbankParseError, match="missing terminator"):
        parse_genbank(text)


def test_trailing_unparsed_content_is_rejected() -> None:
    with pytest.raises(GenbankParseError, match="outside"):
        parse_genbank(genbank() + "unexpected content\n")


def test_duplicate_record_ids_are_rejected() -> None:
    with pytest.raises(GenbankParseError, match="duplicate record ID"):
        parse_genbank(genbank() + genbank())


def test_out_of_bounds_local_feature_is_rejected() -> None:
    text = genbank(features=(SeqFeature(SimpleLocation(90, 110), type="CDS"),))
    with pytest.raises(GenbankParseError, match="outside record bounds"):
        parse_genbank(text)


def test_crlf_and_surrounding_blank_lines() -> None:
    text = "\n" + genbank().replace("\n", "\r\n") + "\n"
    assert len(parse_genbank(text).records) == 1
