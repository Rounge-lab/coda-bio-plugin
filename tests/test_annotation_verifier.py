"""GenBank criteria transport and JSON-compatible verification metadata."""

import json
from io import StringIO

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import SeqFeature, SimpleLocation
from Bio.SeqRecord import SeqRecord
from workflow_coda.artifact_store import JsonValue
from workflow_coda.errors import VerificationError

from coda_bio_plugin.annotation.validation import GenbankParseError
from coda_bio_plugin.annotation.verifier import (
    GENBANK_VERIFIER,
    verify_genbank,
)


def data(
    *,
    record_id: str = "demo.1",
    cds: bool = True,
    defined: bool = True,
) -> bytes:
    sequence = Seq("A" * 100) if defined else Seq(None, length=100)
    record = SeqRecord(sequence, id=record_id, name="demo", description="Demo")
    record.annotations["molecule_type"] = "DNA"
    if cds:
        record.features = [SeqFeature(SimpleLocation(10, 20, strand=1), type="CDS")]
    output = StringIO()
    SeqIO.write(record, output, "genbank")
    return output.getvalue().encode("utf-8")


def test_registration_declaration() -> None:
    assert GENBANK_VERIFIER.format == "bio.genbank"


def test_default_metadata_is_json_compatible() -> None:
    result = verify_genbank(data(), {})
    assert result["format"] == "bio.genbank"
    assert result["status"] == "ok"
    assert result["record_count"] == 1
    assert result["min_records_checked"] == 1
    assert result["require_sequence_checked"] is False
    json.dumps(result)


def test_typed_and_flags_criteria_agree() -> None:
    typed = verify_genbank(
        data(),
        {
            "min_records": 1,
            "required_feature_types": ["CDS"],
            "require_sequence": True,
        },
    )
    flags = verify_genbank(
        data(),
        {
            "min_records": "1",
            "required_feature_types": "CDS",
            "require_sequence": "true",
        },
    )
    assert typed == flags


def test_feature_requirements_apply_to_every_record() -> None:
    artifact = data(record_id="first.1") + data(record_id="second.1", cds=False)
    with pytest.raises(VerificationError, match="second.1.*CDS"):
        verify_genbank(artifact, {"required_feature_types": ["CDS"]})


def test_minimum_records() -> None:
    with pytest.raises(VerificationError, match="at least 2 records"):
        verify_genbank(data(), {"min_records": 2})


def test_undefined_sequence_allowed_by_default() -> None:
    assert verify_genbank(data(defined=False), {})["status"] == "ok"


def test_sequence_requirement() -> None:
    with pytest.raises(VerificationError, match="fully defined sequence"):
        verify_genbank(data(defined=False), {"require_sequence": True})


@pytest.mark.parametrize(
    "criteria",
    [
        {"min_records": True},
        {"min_records": 0},
        {"min_records": -1},
        {"min_records": "1.5"},
        {"required_feature_types": True},
        {"required_feature_types": [""]},
        {"required_feature_types": ["CDS", "CDS"]},
        {"required_feature_types": "CDS,"},
        {"require_sequence": 1},
        {"require_sequence": "yes"},
    ],
)
def test_invalid_criteria_precede_decoding(
    criteria: dict[str, JsonValue],
) -> None:
    with pytest.raises(VerificationError) as caught:
        verify_genbank(b"\xff", criteria)
    assert not isinstance(caught.value.__cause__, UnicodeDecodeError)


def test_unknown_criterion_suggests_name() -> None:
    with pytest.raises(VerificationError, match="did you mean 'min_records'"):
        verify_genbank(data(), {"min_record": 1})


def test_invalid_utf8_retains_cause() -> None:
    with pytest.raises(VerificationError) as caught:
        verify_genbank(b"\xff", {})
    assert isinstance(caught.value.__cause__, UnicodeDecodeError)


def test_parse_failure_retains_cause() -> None:
    with pytest.raises(VerificationError) as caught:
        verify_genbank(b"not GenBank\n", {})
    assert isinstance(caught.value.__cause__, GenbankParseError)
