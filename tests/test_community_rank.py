"""Rank aggregation counts direct mass once and preserves missingness."""

import pytest

from coda_bio_plugin.community.hierarchy import (
    HierarchyAbundance,
    ReconciliationPolicy,
    build_hierarchy,
)
from coda_bio_plugin.community.rank import aggregate_rank
from coda_bio_plugin.taxonomy.abundance_parser import parse_taxonomy_abundance
from coda_bio_plugin.taxonomy.nodes_parser import parse_taxonomy_nodes


def compact(body: str) -> HierarchyAbundance:
    profile = parse_taxonomy_abundance(
        "# schema_version=1.0\n"
        "# ranks=domain,family,genus\n"
        "# units=percent\n"
        "# denominator=supplied_features\n"
        "# completeness=complete\n"
        "feature_id\tdomain\tfamily\tgenus\tabundance\n" + body
    )
    return build_hierarchy(
        profile,
        policy=ReconciliationPolicy(absent_direct_is_zero=True),
    )


def explicit(body: str) -> HierarchyAbundance:
    profile = parse_taxonomy_nodes(
        "# schema_version=1.0\n"
        "# ranks=domain,family,genus\n"
        "# units=percent\n"
        "# denominator=supplied_features\n"
        "# completeness=complete\n"
        "node_id\tparent_id\tnode_kind\trank\tname\tabundance\tvalue_kind\n" + body
    )
    return build_hierarchy(
        profile,
        policy=ReconciliationPolicy(absent_direct_is_zero=False),
    )


def test_duplicate_lineages_aggregate_each_record_once() -> None:
    report = compact(
        "f1\tBacteria\tFamily A\tAlpha\t10\n"
        "f2\tBacteria\tFamily A\tAlpha\t20\n"
        "f3\tBacteria\tFamily A\tBeta\t30\n"
    )
    result = aggregate_rank(report, rank="genus")
    categories = {item.label: item for item in result.categories}

    assert categories["Alpha"].value == 30.0
    assert categories["Beta"].value == 30.0
    assert len(categories["Alpha"].contributing_nodes) == 2
    assert result.total == 60.0
    assert result.known_total == 60.0
    assert all(item.kind == "assigned" for item in result.categories)


def test_skipped_rank_is_unresolved_beneath_nearest_ranked_ancestor() -> None:
    report = compact("f1\tBacteria\t\tAlpha\t40\n")
    family = aggregate_rank(report, rank="family")

    assert len(family.categories) == 1
    category = family.categories[0]
    assert category.kind == "unresolved"
    assert category.label == "Unresolved Family within Bacteria"
    assert category.value == 40.0

    anchor = next(
        node for node in report.profile.nodes if node.node_id == category.anchor_id
    )
    assert anchor.rank == "domain"
    assert len(category.lineage) == 1

    genus = aggregate_rank(report, rank="genus")
    assert genus.categories[0].kind == "assigned"
    assert genus.categories[0].label == "Alpha"


def test_deeper_assignment_does_not_invent_missing_ancestor() -> None:
    report = compact("f1\t\t\tAlpha\t40\n")
    result = aggregate_rank(report, rank="family")

    assert len(result.categories) == 1
    category = result.categories[0]
    assert category.kind == "unknown"
    assert category.lineage == ()
    assert category.value == 40.0
    assert category.label == "No assigned taxonomy at Family"


def test_explicit_unknown_node_does_not_establish_rank_assignment() -> None:
    report = explicit(
        "r\t\troot\t\tRoot\t0\tdirect\nu\tr\tunknown\tgenus\tUnclassified\t40\tdirect\n"
    )
    result = aggregate_rank(report, rank="genus")

    assert len(result.categories) == 1
    assert result.categories[0].kind == "unknown"
    assert result.categories[0].value == 40.0


def test_missing_contribution_keeps_category_lower_bound_separate() -> None:
    report = compact(
        "f1\tBacteria\tFamily A\tAlpha\t10\nf2\tBacteria\tFamily A\tAlpha\t\n"
    )
    result = aggregate_rank(report, rank="genus")
    category = result.categories[0]

    assert category.value is None
    assert category.known_value == 10.0
    assert len(category.contributing_nodes) == 2
    assert len(category.missing_nodes) == 1
    assert result.total is None
    assert result.known_total == 10.0


def test_zero_mass_does_not_create_a_display_category() -> None:
    report = compact(
        "f1\tBacteria\tFamily A\tAlpha\t0\nf2\tBacteria\tFamily A\tBeta\t20\n"
    )
    result = aggregate_rank(report, rank="genus")

    assert [item.label for item in result.categories] == ["Beta"]
    assert result.total == 20.0
    assert report.profile.observations[0].value == 0.0


def test_residual_root_mass_is_unknown_not_additional_clade_mass() -> None:
    report = explicit(
        "r\t\troot\t\tRoot\t100\tclade\n"
        "a\tr\ttaxon\tgenus\tAlpha\t40\tdirect\n"
        "b\tr\ttaxon\tgenus\tBeta\t40\tdirect\n"
    )
    result = aggregate_rank(report, rank="genus")
    categories = {
        item.kind: item for item in result.categories if item.kind != "assigned"
    }

    assert categories["unknown"].value == 20.0
    assert sum(item.known_value for item in result.categories) == 100.0
    assert result.total == 100.0


def test_rank_total_can_be_missing_when_root_clade_total_is_known() -> None:
    report = explicit(
        "r\t\troot\t\tRoot\t100\tclade\n"
        "r\t\troot\t\tRoot\t\tdirect\n"
        "a\tr\ttaxon\tgenus\tAlpha\t40\tdirect\n"
    )
    result = aggregate_rank(report, rank="genus")

    assert report.nodes[0].total == 100.0
    assert result.total is None
    assert result.known_total == 40.0
    unknown = next(item for item in result.categories if item.kind == "unknown")
    assert unknown.value is None
    assert unknown.known_value == 0.0


def test_same_name_under_different_lineages_remains_separate() -> None:
    report = compact(
        "f1\tBacteria\tFamily A\tAlpha\t10\nf2\tBacteria\tFamily B\tAlpha\t20\n"
    )
    result = aggregate_rank(report, rank="genus")

    assert [item.label for item in result.categories] == ["Alpha", "Alpha"]
    assert result.categories[0].anchor_id != result.categories[1].anchor_id
    assert result.categories[0].lineage != result.categories[1].lineage
    assert result.total == 30.0


def test_empty_rank_aggregation_has_no_categories() -> None:
    result = aggregate_rank(compact(""), rank="genus")

    assert result.categories == ()
    assert result.total == 0.0
    assert result.known_total == 0.0


def test_undeclared_rank_is_rejected() -> None:
    with pytest.raises(ValueError, match="not declared"):
        aggregate_rank(compact(""), rank="species")
