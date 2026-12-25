"""Hierarchy reconciliation, rank aggregation, and verifier boundaries."""

import json

import pytest
from workflow_coda.artifact_store import JsonValue
from workflow_coda.errors import VerificationError

from coda_bio_plugin.community.hierarchy import (
    ReconciliationPolicy,
    build_hierarchy,
)
from coda_bio_plugin.community.rank import aggregate_rank
from coda_bio_plugin.community.validation import CommunityValidationError
from coda_bio_plugin.taxonomy.abundance_parser import parse_taxonomy_abundance
from coda_bio_plugin.taxonomy.nodes_parser import parse_taxonomy_nodes
from coda_bio_plugin.taxonomy.verifier import (
    TAXONOMY_VERIFIERS,
    verify_taxonomy_abundance,
    verify_taxonomy_nodes,
)


def metadata(*, units: str = "fraction") -> str:
    return (
        "# schema_version=1.0\n"
        "# ranks=domain,genus,species\n"
        f"# units={units}\n"
        "# denominator=supplied_features\n"
        "# completeness=subset\n"
    )


def compact(body: str, *, units: str = "fraction") -> str:
    return metadata(units=units) + "domain\tgenus\tspecies\tabundance\n" + body


def explicit(body: str) -> str:
    return (
        metadata()
        + "node_id\tparent_id\tnode_kind\trank\tname\tabundance\tvalue_kind\n"
        + body
    )


def test_compact_totals_and_rank_mass_are_non_overlapping() -> None:
    profile = parse_taxonomy_abundance(
        compact("Bacteria\tBlautia\t\t0.12\nBacteria\tBlautia\t\t0.23\n")
    )
    hierarchy = build_hierarchy(
        profile,
        policy=ReconciliationPolicy(absent_direct_is_zero=True),
    )
    root = next(node for node in hierarchy.nodes if node.node_id == "root")
    assert root.total == pytest.approx(0.35)
    assert root.direct == 0
    assert root.known_total == pytest.approx(0.35)

    rank = aggregate_rank(hierarchy, rank="genus")
    assert len(rank.categories) == 1
    assert rank.categories[0].kind == "assigned"
    assert rank.categories[0].label == "Blautia"
    assert rank.categories[0].value == pytest.approx(0.35)
    assert rank.total == pytest.approx(0.35)


def test_skipped_rank_does_not_invent_taxonomy() -> None:
    hierarchy = build_hierarchy(
        parse_taxonomy_abundance(compact("Bacteria\t\tKnown species\t0.2\n")),
        policy=ReconciliationPolicy(absent_direct_is_zero=True),
    )
    category = aggregate_rank(hierarchy, rank="genus").categories[0]
    assert category.kind == "unresolved"
    assert "Bacteria" in category.label
    assert category.value == 0.2


def test_unassigned_taxonomy_and_missing_mass_remain_distinct() -> None:
    hierarchy = build_hierarchy(
        parse_taxonomy_abundance(compact("\t\t\t0.2\n\t\t\t\n")),
        policy=ReconciliationPolicy(absent_direct_is_zero=True),
    )
    root = next(node for node in hierarchy.nodes if node.node_id == "root")
    assert root.total is None
    assert root.known_total == 0.2

    rank = aggregate_rank(hierarchy, rank="genus")
    assert rank.total is None
    assert rank.known_total == 0.2
    assert len(rank.categories) == 1
    assert rank.categories[0].kind == "unknown"
    assert rank.categories[0].value is None
    assert rank.categories[0].missing_nodes


def test_clade_residual_is_inferred_without_double_counting() -> None:
    hierarchy = build_hierarchy(
        parse_taxonomy_nodes(
            explicit(
                "r\t\troot\t\tAll\t0.4\tclade\n"
                "g\tr\ttaxon\tgenus\tBlautia\t0.3\tclade\n"
            )
        ),
        policy=ReconciliationPolicy(absent_direct_is_zero=False),
    )
    nodes = {node.node_id: node for node in hierarchy.nodes}
    assert nodes["r"].direct == pytest.approx(0.1)
    assert nodes["r"].direct_is_residual
    assert nodes["g"].direct == 0.3
    assert aggregate_rank(hierarchy, rank="genus").total == pytest.approx(0.4)


def test_explicit_missing_total_preserves_lower_bound() -> None:
    hierarchy = build_hierarchy(
        parse_taxonomy_nodes(
            explicit(
                "r\t\troot\t\tAll\t\tclade\n"
                "r\t\troot\t\tAll\t0\tdirect\n"
                "g\tr\ttaxon\tgenus\tBlautia\t0.2\tdirect\n"
            )
        ),
        policy=ReconciliationPolicy(absent_direct_is_zero=False),
    )
    nodes = {node.node_id: node for node in hierarchy.nodes}
    assert nodes["r"].total is None
    assert nodes["r"].known_total == 0.2


def test_explicit_missing_direct_is_not_inferred() -> None:
    hierarchy = build_hierarchy(
        parse_taxonomy_nodes(
            explicit("r\t\troot\t\tAll\t0.2\tclade\nr\t\troot\t\tAll\t\tdirect\n")
        ),
        policy=ReconciliationPolicy(absent_direct_is_zero=True),
    )
    assert hierarchy.nodes[0].total == 0.2
    assert hierarchy.nodes[0].direct is None
    assert not hierarchy.nodes[0].direct_is_residual


@pytest.mark.parametrize(
    ("units", "values"),
    [
        ("fraction", ("0.8", "0.7")),
        ("percent", ("80", "70")),
    ],
)
def test_derived_relative_abundance_bounds(
    units: str,
    values: tuple[str, str],
) -> None:
    profile = parse_taxonomy_abundance(
        compact(
            f"Bacteria\tA\t\t{values[0]}\nBacteria\tB\t\t{values[1]}\n",
            units=units,
        )
    )
    with pytest.raises(CommunityValidationError, match="maximum"):
        build_hierarchy(
            profile,
            policy=ReconciliationPolicy(absent_direct_is_zero=True),
        )


def test_count_totals_have_no_relative_abundance_bound() -> None:
    hierarchy = build_hierarchy(
        parse_taxonomy_abundance(
            compact("Bacteria\tA\t\t80\nBacteria\tB\t\t70\n", units="count")
        ),
        policy=ReconciliationPolicy(absent_direct_is_zero=True),
    )
    assert hierarchy.nodes[0].total == 150


def test_machine_arithmetic_allowance_preserves_reported_total() -> None:
    hierarchy = build_hierarchy(
        parse_taxonomy_nodes(
            explicit(
                "r\t\troot\t\tAll\t0.3\tclade\n"
                "a\tr\ttaxon\tgenus\tA\t0.1\tdirect\n"
                "b\tr\ttaxon\tgenus\tB\t0.2\tdirect\n"
            )
        ),
        policy=ReconciliationPolicy(absent_direct_is_zero=False),
    )
    assert hierarchy.nodes[0].total == 0.3
    assert hierarchy.nodes[0].direct == 0
    assert hierarchy.notes


def test_material_inconsistency_is_not_machine_rounding() -> None:
    with pytest.raises(CommunityValidationError, match="exceeds"):
        build_hierarchy(
            parse_taxonomy_nodes(
                explicit(
                    "r\t\troot\t\tAll\t0.3\tclade\n"
                    "a\tr\ttaxon\tgenus\tA\t0.31\tdirect\n"
                )
            ),
            policy=ReconciliationPolicy(absent_direct_is_zero=False),
        )


def test_incomplete_subtree_lower_bound_constrains_parent() -> None:
    with pytest.raises(CommunityValidationError, match="exceeds"):
        build_hierarchy(
            parse_taxonomy_nodes(
                explicit(
                    "r\t\troot\t\tAll\t0.4\tclade\n"
                    "d\tr\ttaxon\tdomain\tBacteria\t\tclade\n"
                    "g\td\ttaxon\tgenus\tBlautia\t0.5\tdirect\n"
                )
            ),
            policy=ReconciliationPolicy(absent_direct_is_zero=False),
        )


def test_verifier_record_is_json_compatible() -> None:
    record = verify_taxonomy_abundance(
        compact("Bacteria\tBlautia\t\t0.2\n").encode(),
        {"min_rows": "1", "required_ranks": "domain,genus"},
    )
    assert record["format"] == "bio.taxonomy_abundance"
    assert record["status"] == "ok"
    assert record["row_count"] == 1
    assert record["root_total"] == 0.2
    assert record["required_ranks_checked"] == ["domain", "genus"]
    json.dumps(record, allow_nan=False)


@pytest.mark.parametrize("required", [["genus"], "genus"])
def test_required_ranks_accept_both_transports(required: JsonValue) -> None:
    record = verify_taxonomy_abundance(
        compact("").encode(),
        {"required_ranks": required},
    )
    assert record["required_ranks_checked"] == ["genus"]


def test_structural_rows_do_not_satisfy_min_rows() -> None:
    data = explicit("r\t\troot\t\tAll\t\t\n").encode()
    assert verify_taxonomy_nodes(data, {})["row_count"] == 0

    with pytest.raises(VerificationError, match="observation rows"):
        verify_taxonomy_nodes(data, {"min_rows": 1})


def test_missing_observation_counts_as_record() -> None:
    record = verify_taxonomy_nodes(
        explicit("r\t\troot\t\tAll\t\tclade\n").encode(),
        {"min_rows": 1},
    )
    assert record["row_count"] == 1
    assert record["missing_observation_count"] == 1
    assert record["root_total"] is None


@pytest.mark.parametrize("value", [True, -1, 1.5, "1.5", None])
def test_invalid_min_rows_precedes_decoding(value: JsonValue) -> None:
    with pytest.raises(VerificationError, match="min_rows"):
        verify_taxonomy_abundance(b"\xff", {"min_rows": value})


def test_unknown_criterion_suggests_correct_name() -> None:
    with pytest.raises(VerificationError, match="did you mean 'min_rows'"):
        verify_taxonomy_abundance(b"\xff", {"min_row": 1})


def test_invalid_utf8_retains_cause() -> None:
    with pytest.raises(VerificationError) as caught:
        verify_taxonomy_nodes(b"\xff", {})
    assert isinstance(caught.value.__cause__, UnicodeDecodeError)


def test_reconciliation_error_retains_cause() -> None:
    with pytest.raises(VerificationError) as caught:
        verify_taxonomy_abundance(
            compact("Bacteria\tA\t\t0.8\nBacteria\tB\t\t0.7\n").encode(),
            {},
        )
    assert isinstance(caught.value.__cause__, CommunityValidationError)


def test_verifier_roster() -> None:
    assert [item.format for item in TAXONOMY_VERIFIERS] == [
        "bio.taxonomy_abundance",
        "bio.taxonomy_nodes",
    ]


@pytest.mark.parametrize(
    "value",
    [
        None,
        True,
        1,
        ["genus", 1],
        "genus,",
        ["genus", ""],
        "genus,genus",
        ["genus", "genus"],
    ],
)
def test_invalid_required_ranks_precede_decoding(value: JsonValue) -> None:
    with pytest.raises(VerificationError, match="required_ranks"):
        verify_taxonomy_abundance(
            b"\xff",
            {"required_ranks": value},
        )


@pytest.mark.parametrize("value", ["", []])
def test_empty_required_ranks_are_valid(value: JsonValue) -> None:
    record = verify_taxonomy_abundance(
        compact("").encode(),
        {"required_ranks": value},
    )
    assert record["required_ranks_checked"] == []


def test_required_ranks_check_declaration_not_assignment() -> None:
    record = verify_taxonomy_abundance(
        compact("\t\t\t0.2\n").encode(),
        {"required_ranks": ["genus"]},
    )
    assert record["required_ranks_checked"] == ["genus"]


def test_missing_required_ranks_preserve_requirement_order() -> None:
    with pytest.raises(VerificationError) as caught:
        verify_taxonomy_abundance(
            compact("").encode(),
            {"required_ranks": ["family", "order"]},
        )
    assert "required ranks not declared: 'family', 'order'" in str(caught.value)


def test_source_tolerance_is_distinct_from_machine_allowance() -> None:
    hierarchy = build_hierarchy(
        parse_taxonomy_nodes(
            explicit(
                "r\t\troot\t\tAll\t0.3\tclade\na\tr\ttaxon\tgenus\tA\t0.301\tdirect\n"
            )
        ),
        policy=ReconciliationPolicy(
            absent_direct_is_zero=False,
            tolerance=0.002,
        ),
    )
    assert hierarchy.nodes[0].total == 0.3
    assert hierarchy.nodes[0].direct == 0
    assert hierarchy.notes


def test_unknown_rank_is_rejected() -> None:
    hierarchy = build_hierarchy(
        parse_taxonomy_abundance(compact("")),
        policy=ReconciliationPolicy(absent_direct_is_zero=True),
    )
    with pytest.raises(ValueError, match="not declared"):
        aggregate_rank(hierarchy, rank="family")


def test_zero_mass_does_not_create_rank_categories() -> None:
    hierarchy = build_hierarchy(
        parse_taxonomy_abundance(compact("Bacteria\tBlautia\t\t0\n")),
        policy=ReconciliationPolicy(absent_direct_is_zero=True),
    )
    rank = aggregate_rank(hierarchy, rank="genus")
    assert rank.categories == ()
    assert rank.total == 0


def test_plugin_registers_taxonomy_without_removing_existing_verifiers() -> None:
    from coda_bio_plugin.plugin import get_plugin

    formats = {verifier.format for verifier in get_plugin().artifact_verifiers}
    assert {
        "bio.taxonomy_abundance",
        "bio.taxonomy_nodes",
        "bio.fastqc",
        "bio.fastp",
        "bio.quast_report",
        "bio.checkv_quality_summary",
    } <= formats
