"""Taxonomy verification criteria and reconciled manifest records."""

from collections.abc import Callable, Mapping

import pytest
from workflow_coda.artifact_store import JsonValue
from workflow_coda.errors import VerificationError

from coda_bio_plugin.taxonomy.verifier import (
    TAXONOMY_VERIFIERS,
    verify_taxonomy_abundance,
    verify_taxonomy_nodes,
)

type Verifier = Callable[
    [bytes, Mapping[str, JsonValue]],
    dict[str, JsonValue],
]

METADATA = (
    "# schema_version=1.0\n"
    "# ranks=domain,genus\n"
    "# units=percent\n"
    "# denominator=supplied_features\n"
    "# completeness=complete\n"
)

COMPACT = (
    METADATA + "feature_id\tdomain\tgenus\tabundance\n"
    "f1\tBacteria\tAlpha\t40\n"
    "f2\tBacteria\tBeta\t20\n"
).encode()

NODES = (
    METADATA + "node_id\tparent_id\tnode_kind\trank\tname\tabundance\tvalue_kind\n"
    "r\t\troot\t\tRoot\t60\tclade\n"
    "a\tr\ttaxon\tgenus\tAlpha\t40\tdirect\n"
).encode()

CASES: tuple[tuple[Verifier, bytes, str], ...] = (
    (verify_taxonomy_abundance, COMPACT, "bio.taxonomy_abundance"),
    (verify_taxonomy_nodes, NODES, "bio.taxonomy_nodes"),
)


def test_registered_verifiers() -> None:
    assert [(item.format, item.verify) for item in TAXONOMY_VERIFIERS] == [
        ("bio.taxonomy_abundance", verify_taxonomy_abundance),
        ("bio.taxonomy_nodes", verify_taxonomy_nodes),
    ]


@pytest.mark.parametrize(("verify", "data", "format_name"), CASES)
def test_records_preserve_scope_and_reconciled_total(
    verify: Verifier,
    data: bytes,
    format_name: str,
) -> None:
    record = verify(data, {})

    assert record["format"] == format_name
    assert record["status"] == "ok"
    assert record["schema_version"] == "1.0"
    assert record["profile_count"] == 1
    assert record["row_count"] == 2
    assert record["available_ranks"] == ["domain", "genus"]
    assert record["units"] == "percent"
    assert record["denominator"] == "supplied_features"
    assert record["completeness"] == "complete"
    assert record["root_total"] == 60.0
    assert record["missing_observation_count"] == 0
    assert record["unresolved_direct_node_count"] == 0
    assert record["min_rows_checked"] == 0
    assert record["required_ranks_checked"] == []


@pytest.mark.parametrize(("verify", "data", "_format_name"), CASES)
def test_typed_and_flags_criteria_agree(
    verify: Verifier,
    data: bytes,
    _format_name: str,
) -> None:
    typed = verify(
        data,
        {"min_rows": 2, "required_ranks": ["domain", "genus"]},
    )
    flags = verify(
        data,
        {"min_rows": "2", "required_ranks": "domain, genus"},
    )

    assert typed == flags
    assert typed["min_rows_checked"] == 2
    assert typed["required_ranks_checked"] == ["domain", "genus"]


@pytest.mark.parametrize(
    ("criteria", "message"),
    [
        ({"min_row": 0}, "did you mean 'min_rows'"),
        ({"min_rows": True}, "non-negative integer"),
        ({"min_rows": -1}, "non-negative integer"),
        ({"min_rows": 1.5}, "non-negative integer"),
        ({"min_rows": " 2"}, "non-negative integer"),
        ({"required_ranks": True}, "list of rank keys"),
        ({"required_ranks": [1]}, "list of rank keys"),
        ({"required_ranks": [""]}, "empty name"),
        ({"required_ranks": "domain,"}, "empty name"),
        ({"required_ranks": ["domain", "domain"]}, "twice"),
        ({"required_ranks": ["species"]}, "required ranks not declared"),
        ({"min_rows": 3}, "at least 3"),
    ],
)
def test_invalid_criteria_teach(
    criteria: dict[str, JsonValue],
    message: str,
) -> None:
    with pytest.raises(VerificationError, match=message):
        verify_taxonomy_abundance(COMPACT, criteria)


@pytest.mark.parametrize(("verify", "_data", "_format_name"), CASES)
def test_invalid_utf8_is_a_verification_error(
    verify: Verifier,
    _data: bytes,
    _format_name: str,
) -> None:
    with pytest.raises(VerificationError, match="invalid UTF-8") as caught:
        verify(b"\xff", {})
    assert caught.value.__cause__ is not None


def test_explicit_missing_abundance_is_valid_but_not_established() -> None:
    data = (
        METADATA + "feature_id\tdomain\tgenus\tabundance\n"
        "f1\tBacteria\tAlpha\t40\n"
        "f2\tBacteria\tBeta\t\n"
    ).encode()

    record = verify_taxonomy_abundance(data, {})

    assert record["status"] == "ok"
    assert record["root_total"] is None
    assert record["missing_observation_count"] == 1
    assert record["unresolved_direct_node_count"] == 1


def test_min_rows_counts_observations_not_structural_nodes() -> None:
    data = (
        METADATA + "node_id\tparent_id\tnode_kind\trank\tname\tabundance\tvalue_kind\n"
        "r\t\troot\t\tRoot\t\t\n"
        "a\tr\ttaxon\tgenus\tAlpha\t\t\n"
    ).encode()

    record = verify_taxonomy_nodes(data, {})
    assert record["node_count"] == 2
    assert record["row_count"] == 0

    with pytest.raises(VerificationError, match="observation rows, got 0"):
        verify_taxonomy_nodes(data, {"min_rows": 1})


def test_cumulative_percent_mass_cannot_exceed_denominator() -> None:
    data = (
        METADATA + "feature_id\tdomain\tgenus\tabundance\n"
        "f1\tBacteria\tAlpha\t60\n"
        "f2\tBacteria\tBeta\t60\n"
    ).encode()

    with pytest.raises(VerificationError, match="units' maximum") as caught:
        verify_taxonomy_abundance(data, {})
    assert caught.value.__cause__ is not None


def test_conflicting_clade_constraint_is_rejected() -> None:
    data = NODES.replace(b"Root\t60\tclade", b"Root\t30\tclade")

    with pytest.raises(VerificationError, match="exceeds reported clade total"):
        verify_taxonomy_nodes(data, {})


def test_required_ranks_mean_declared_not_fully_assigned() -> None:
    data = (
        METADATA + "feature_id\tdomain\tgenus\tabundance\nf1\tBacteria\t\t40\n"
    ).encode()

    record = verify_taxonomy_abundance(data, {"required_ranks": ["genus"]})
    assert record["status"] == "ok"
    assert record["required_ranks_checked"] == ["genus"]
