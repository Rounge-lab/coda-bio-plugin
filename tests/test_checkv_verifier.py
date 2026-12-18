"""CheckV verification is independent of biological quality."""

from pathlib import Path

import pytest
from workflow_coda.artifact_store import JsonValue
from workflow_coda.errors import VerificationError

from coda_bio_plugin.checkv.parser import FORMAT, REQUIRED_COLUMNS
from coda_bio_plugin.checkv.verifier import CHECKV_VERIFIER, verify_checkv

EXAMPLE = Path("docs/examples/checkv/quality_summary.tsv")
EMPTY = ("\t".join(REQUIRED_COLUMNS) + "\n").encode("utf-8")

PARTIAL = (
    "\t".join(REQUIRED_COLUMNS)
    + "\n"
    + "fragment\t5000\tNo\tNA\t5\t0\t0\tNot-determined\t"
    "Genome-fragment\tNA\tNA\t0.0\t1.0\tno viral genes detected\n"
).encode("utf-8")


def test_example_verification_record() -> None:
    assert CHECKV_VERIFIER.format == FORMAT
    assert CHECKV_VERIFIER.verify(EXAMPLE.read_bytes(), {}) == {
        "format": FORMAT,
        "status": "ok",
        "row_count": 195,
        "min_rows_checked": 0,
        "completeness_available_count": 192,
        "warning_row_count": 37,
        "additional_columns": [],
    }


def test_low_quality_and_warnings_do_not_fail_verification() -> None:
    record = verify_checkv(PARTIAL, {})
    assert record["status"] == "ok"
    assert record["row_count"] == 1
    assert record["completeness_available_count"] == 0
    assert record["warning_row_count"] == 1


def test_header_only_allowed_by_default() -> None:
    assert verify_checkv(EMPTY, {}) == {
        "format": FORMAT,
        "status": "ok",
        "row_count": 0,
        "min_rows_checked": 0,
        "completeness_available_count": 0,
        "warning_row_count": 0,
        "additional_columns": [],
    }


@pytest.mark.parametrize("minimum", [0, 1, "0", "1", "01"])
def test_typed_and_flag_min_rows(minimum: int | str) -> None:
    record = verify_checkv(PARTIAL, {"min_rows": minimum})
    assert record["min_rows_checked"] == int(minimum)
    assert record["status"] == "ok"


@pytest.mark.parametrize(
    ("data", "minimum", "message"),
    [
        (EMPTY, 1, "requires at least 1 rows, got 0"),
        (PARTIAL, 2, "requires at least 2 rows, got 1"),
    ],
)
def test_minimum_row_requirement(
    data: bytes,
    minimum: int,
    message: str,
) -> None:
    with pytest.raises(VerificationError, match=message):
        verify_checkv(data, {"min_rows": minimum})


@pytest.mark.parametrize(
    "value",
    [True, False, -1, 1.5, None, "", "-1", "1.0", " 1 ", [], {}],
)
def test_invalid_min_rows(value: JsonValue) -> None:
    with pytest.raises(VerificationError, match="non-negative integer"):
        verify_checkv(PARTIAL, {"min_rows": value})


def test_unknown_criterion_suggests_correct_name() -> None:
    with pytest.raises(
        VerificationError,
        match="did you mean 'min_rows'",
    ):
        verify_checkv(PARTIAL, {"min_row": 1})


def test_criteria_errors_precede_byte_decoding() -> None:
    with pytest.raises(VerificationError, match="unknown criterion"):
        verify_checkv(b"\xff", {"unexpected": True})


def test_invalid_utf8_retains_cause() -> None:
    with pytest.raises(VerificationError, match="invalid UTF-8") as caught:
        verify_checkv(b"\xff", {})
    assert isinstance(caught.value.__cause__, UnicodeDecodeError)


def test_parse_error_retains_cause() -> None:
    with pytest.raises(VerificationError, match="missing TSV header") as caught:
        verify_checkv(b"", {})
    assert caught.value.__cause__ is not None


def test_additional_columns_preserve_order() -> None:
    lines = PARTIAL.decode("utf-8").splitlines()
    data = (
        lines[0] + "\tExtra B\tExtra A\n" + lines[1] + "\tkeep\talso keep\n"
    ).encode("utf-8")
    assert verify_checkv(data, {})["additional_columns"] == ["Extra B", "Extra A"]
