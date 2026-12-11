"""QUAST verifier criteria, records, and diagnostic behavior."""

import pytest
from workflow_coda.artifact_store import JsonValue
from workflow_coda.errors import VerificationError

from coda_bio_plugin.quast.parser import QuastParseError
from coda_bio_plugin.quast.verifier import (
    QUAST_VERIFIERS,
    verify_quast_report,
    verify_quast_summary,
)

REPORT = b"Assembly\tA\tB\n# contigs\t0\t10\nNGA50\t-\t-\n"
SUMMARY = b"Assemblies\tA\tB\nReference alpha\t-\t-\n"


def test_verifier_roster() -> None:
    assert [item.format for item in QUAST_VERIFIERS] == [
        "bio.quast_report",
        "bio.quast_misassemblies_report",
        "bio.quast_unaligned_report",
        "bio.quast_summary",
    ]


@pytest.mark.parametrize(
    "format_",
    [
        "bio.quast_report",
        "bio.quast_misassemblies_report",
        "bio.quast_unaligned_report",
    ],
)
def test_report_verification_records(format_: str) -> None:
    verifier = next(item for item in QUAST_VERIFIERS if item.format == format_)
    assert verifier.verify(REPORT, {}) == {
        "format": format_,
        "status": "ok",
        "assembly_count": 2,
        "row_count": 2,
        "required_metrics_checked": [],
    }


@pytest.mark.parametrize(
    "required",
    [
        ["# contigs", "NGA50"],
        "# contigs,NGA50",
        " # contigs , NGA50 ",
    ],
)
def test_required_metrics_transport(required: JsonValue) -> None:
    record = verify_quast_report(REPORT, {"required_metrics": required})
    assert record["required_metrics_checked"] == ["# contigs", "NGA50"]


@pytest.mark.parametrize("required", ["", "   ", []])
def test_empty_requirements(required: JsonValue) -> None:
    record = verify_quast_report(REPORT, {"required_metrics": required})
    assert record["required_metrics_checked"] == []


def test_required_unavailable_metric_satisfies_presence() -> None:
    record = verify_quast_report(
        REPORT,
        {"required_metrics": ["NGA50"]},
    )
    assert record["status"] == "ok"


def test_unknown_literal_metric_can_be_required() -> None:
    record = verify_quast_report(
        b"Assembly\tA\nFuture metric\tliteral\n",
        {"required_metrics": ["Future metric"]},
    )
    assert record["required_metrics_checked"] == ["Future metric"]


def test_missing_required_metrics() -> None:
    with pytest.raises(VerificationError, match="required metrics missing") as exc:
        verify_quast_report(
            REPORT,
            {"required_metrics": ["Reference length", "Genome fraction (%)"]},
        )
    assert "Reference length" in str(exc.value)
    assert "Genome fraction (%)" in str(exc.value)


@pytest.mark.parametrize("value", [None, 1, True, {}, ["# contigs", 1]])
def test_invalid_required_metrics_type(value: JsonValue) -> None:
    with pytest.raises(VerificationError, match="must be a list"):
        verify_quast_report(REPORT, {"required_metrics": value})


@pytest.mark.parametrize("value", [",", "# contigs,", [""], ["   "]])
def test_empty_required_metric_name(value: JsonValue) -> None:
    with pytest.raises(VerificationError, match="empty name"):
        verify_quast_report(REPORT, {"required_metrics": value})


@pytest.mark.parametrize(
    "value",
    [
        "# contigs,# contigs",
        ["# contigs", " # contigs "],
    ],
)
def test_duplicate_required_metric(value: JsonValue) -> None:
    with pytest.raises(VerificationError, match="twice"):
        verify_quast_report(REPORT, {"required_metrics": value})


def test_unknown_report_criterion_has_suggestion() -> None:
    with pytest.raises(VerificationError, match="did you mean") as exc:
        verify_quast_report(REPORT, {"required_metric": []})
    assert "'required_metrics'" in str(exc.value)
    assert "accepted criteria" in str(exc.value)


def test_report_rejects_summary_criterion() -> None:
    with pytest.raises(VerificationError, match="unknown criterion"):
        verify_quast_report(REPORT, {"metric": "nga50"})


def test_all_unavailable_summary_verifies() -> None:
    assert verify_quast_summary(SUMMARY, {"metric": "nga50"}) == {
        "format": "bio.quast_summary",
        "status": "ok",
        "assembly_count": 2,
        "row_count": 1,
        "metric": "nga50",
    }


@pytest.mark.parametrize(
    ("metric", "value"),
    [
        ("genome_fraction", "100.0"),
        ("nga50", "10000"),
        ("misassemblies", "0"),
        ("mismatches_per_100_kbp", "125.5"),
    ],
)
def test_supported_summary_metrics(metric: str, value: str) -> None:
    data = f"Assemblies\tA\nReference\t{value}\n".encode()
    record = verify_quast_summary(data, {"metric": metric})
    assert record["metric"] == metric
    assert record["status"] == "ok"


@pytest.mark.parametrize("value", [None, "", "NGA50", "unknown", 1, True])
def test_invalid_summary_metric(value: JsonValue) -> None:
    with pytest.raises(VerificationError, match="'metric' is required"):
        verify_quast_summary(SUMMARY, {"metric": value})


def test_missing_summary_metric() -> None:
    with pytest.raises(VerificationError, match="'metric' is required"):
        verify_quast_summary(SUMMARY, {})


def test_summary_rejects_report_criteria() -> None:
    with pytest.raises(VerificationError, match="unknown criterion"):
        verify_quast_summary(
            SUMMARY,
            {"metric": "nga50", "required_metrics": []},
        )


def test_header_only_report_verifies_without_requirements() -> None:
    record = verify_quast_report(b"Assembly\tA\n", {})
    assert record["row_count"] == 0


def test_header_only_report_fails_required_metric() -> None:
    with pytest.raises(VerificationError, match="required metrics missing"):
        verify_quast_report(
            b"Assembly\tA\n",
            {"required_metrics": ["# contigs"]},
        )


def test_invalid_utf8_retains_cause() -> None:
    with pytest.raises(VerificationError, match="invalid UTF-8") as exc:
        verify_quast_report(b"\xff", {})
    assert isinstance(exc.value.__cause__, UnicodeDecodeError)


@pytest.mark.parametrize(
    "data",
    [
        b"Assembly\tA\n# contigs\t-1\n",
        b"Assembly\tA\n# contigs\t1\t2\n",
        b"Assembly\tA\nGC (%)\t101\n",
    ],
)
def test_invalid_report_retains_parser_cause(data: bytes) -> None:
    with pytest.raises(VerificationError, match="bio.quast_report") as exc:
        verify_quast_report(data, {})
    assert isinstance(exc.value.__cause__, QuastParseError)


def test_invalid_summary_retains_parser_cause() -> None:
    with pytest.raises(VerificationError, match="at most 100") as exc:
        verify_quast_summary(
            b"Assemblies\tA\nReference\t101\n",
            {"metric": "genome_fraction"},
        )
    assert isinstance(exc.value.__cause__, QuastParseError)


def test_criteria_validation_precedes_decoding() -> None:
    with pytest.raises(VerificationError, match="unknown criterion"):
        verify_quast_report(b"\xff", {"unsupported": True})


def test_record_does_not_invent_producer_version() -> None:
    record = verify_quast_report(REPORT, {})
    assert "quast_version" not in record
    assert "producer_version" not in record
