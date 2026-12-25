"""Hierarchy reconciliation preserves constraints and missingness."""

import pytest

from coda_bio_plugin.community.hierarchy import (
    HierarchyAbundance,
    ReconciliationPolicy,
    build_hierarchy,
)
from coda_bio_plugin.community.validation import CommunityValidationError
from coda_bio_plugin.taxonomy.abundance_parser import parse_taxonomy_abundance
from coda_bio_plugin.taxonomy.nodes_parser import parse_taxonomy_nodes


def explicit(body: str, *, units: str = "percent") -> str:
    return (
        "# schema_version=1.0\n"
        "# ranks=domain,genus\n"
        f"# units={units}\n"
        "# denominator=supplied_features\n"
        "# completeness=complete\n"
        "node_id\tparent_id\tnode_kind\trank\tname\tabundance\tvalue_kind\n" + body
    )


def hierarchy(
    body: str,
    *,
    absent_direct_is_zero: bool = False,
    tolerance: float = 0.0,
    units: str = "percent",
) -> HierarchyAbundance:
    return build_hierarchy(
        parse_taxonomy_nodes(explicit(body, units=units)),
        policy=ReconciliationPolicy(
            absent_direct_is_zero=absent_direct_is_zero,
            tolerance=tolerance,
        ),
    )


def test_clade_total_establishes_residual_without_double_counting() -> None:
    report = hierarchy(
        "r\t\troot\t\tRoot\t100\tclade\n"
        "a\tr\ttaxon\tgenus\tAlpha\t40\tdirect\n"
        "b\tr\ttaxon\tgenus\tBeta\t40\tdirect\n"
    )
    nodes = {item.node_id: item for item in report.nodes}
    root = nodes["r"]

    assert root.total == 100.0
    assert root.direct == 20.0
    assert root.known_total == 100.0
    assert root.direct_is_residual
    assert root.has_total_observation
    assert not root.has_direct_observation
    assert root.reported_total == 100.0
    assert root.reported_direct is None
    assert sum(item.direct or 0 for item in report.nodes) == 100.0


def test_direct_and_clade_observations_are_separate_constraints() -> None:
    report = hierarchy(
        "r\t\troot\t\tRoot\t20\tdirect\n"
        "r\t\troot\t\tRoot\t60\tclade\n"
        "a\tr\ttaxon\tgenus\tAlpha\t40\tdirect\n"
    )
    root = report.nodes[0]

    assert root.total == 60.0
    assert root.direct == 20.0
    assert root.reported_total == 60.0
    assert root.reported_direct == 20.0
    assert not root.direct_is_residual
    assert len(report.profile.observations) == 3


def test_explicit_missing_direct_never_becomes_residual_or_zero() -> None:
    body = (
        "r\t\troot\t\tRoot\t100\tclade\n"
        "r\t\troot\t\tRoot\t\tdirect\n"
        "a\tr\ttaxon\tgenus\tAlpha\t40\tdirect\n"
    )

    for absent_is_zero in (False, True):
        report = hierarchy(body, absent_direct_is_zero=absent_is_zero)
        root = report.nodes[0]

        assert root.total == 100.0
        assert root.known_total == 100.0
        assert root.direct is None
        assert root.has_direct_observation
        assert not root.direct_is_residual


def test_explicit_missing_clade_remains_missing_despite_known_mass() -> None:
    report = hierarchy(
        "r\t\troot\t\tRoot\t0\tdirect\n"
        "r\t\troot\t\tRoot\t\tclade\n"
        "a\tr\ttaxon\tgenus\tAlpha\t40\tdirect\n"
    )
    root = report.nodes[0]

    assert root.total is None
    assert root.known_total == 40.0
    assert root.direct == 0.0
    assert root.has_total_observation
    assert root.reported_total is None


def test_absent_direct_policy_applies_only_to_absent_records() -> None:
    body = "r\t\troot\t\tRoot\t\t\na\tr\ttaxon\tgenus\tAlpha\t40\tdirect\n"
    strict = hierarchy(body)
    structural_zero = hierarchy(body, absent_direct_is_zero=True)

    assert strict.nodes[0].direct is None
    assert strict.nodes[0].total is None
    assert strict.nodes[0].known_total == 40.0

    assert structural_zero.nodes[0].direct == 0.0
    assert structural_zero.nodes[0].total == 40.0
    assert not structural_zero.nodes[0].direct_is_residual


def test_incomplete_children_prevent_residual_inference() -> None:
    report = hierarchy(
        "r\t\troot\t\tRoot\t100\tclade\n"
        "a\tr\ttaxon\tgenus\tAlpha\t40\tdirect\n"
        "b\tr\ttaxon\tgenus\tBeta\t\tdirect\n"
    )
    nodes = {item.node_id: item for item in report.nodes}

    assert nodes["r"].total == 100.0
    assert nodes["r"].direct is None
    assert not nodes["r"].direct_is_residual
    assert nodes["b"].total is None
    assert nodes["b"].known_total == 0.0


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (
            "r\t\troot\t\tRoot\t30\tclade\na\tr\ttaxon\tgenus\tAlpha\t40\tdirect\n",
            "exceeds reported clade total",
        ),
        (
            "r\t\troot\t\tRoot\t100\tclade\n"
            "r\t\troot\t\tRoot\t10\tdirect\n"
            "a\tr\ttaxon\tgenus\tAlpha\t40\tdirect\n",
            "does not match",
        ),
        (
            "r\t\troot\t\tRoot\t100\tclade\n"
            "r\t\troot\t\tRoot\t70\tdirect\n"
            "a\tr\ttaxon\tgenus\tAlpha\t40\tdirect\n",
            "exceeds reported clade total",
        ),
    ],
)
def test_incompatible_constraints_are_rejected(body: str, message: str) -> None:
    with pytest.raises(CommunityValidationError, match=message):
        hierarchy(body)


def test_source_tolerance_clamps_negative_residual_without_changing_source() -> None:
    body = "r\t\troot\t\tRoot\t50\tclade\na\tr\ttaxon\tgenus\tAlpha\t50.01\tdirect\n"

    with pytest.raises(CommunityValidationError):
        hierarchy(body)

    report = hierarchy(body, tolerance=0.02)
    root = report.nodes[0]

    assert root.direct == 0.0
    assert root.total == 50.0
    assert root.reported_total == 50.0
    assert root.direct_is_residual
    assert len(report.notes) == 1
    assert "negative residual" in report.notes[0]
    assert "reported clade total is unchanged" in report.notes[0]


def test_arithmetic_allowance_handles_fraction_summation_noise() -> None:
    report = hierarchy(
        "r\t\troot\t\tRoot\t0.3\tclade\n"
        "a\tr\ttaxon\tgenus\tAlpha\t0.1\tdirect\n"
        "b\tr\ttaxon\tgenus\tBeta\t0.2\tdirect\n",
        units="fraction",
    )

    assert report.nodes[0].total == 0.3
    assert report.nodes[0].direct == 0.0
    assert report.nodes[0].reported_total == 0.3


def test_missing_total_cannot_hide_out_of_bounds_known_mass() -> None:
    with pytest.raises(CommunityValidationError, match="units' maximum"):
        hierarchy(
            "r\t\troot\t\tRoot\t\tdirect\n"
            "a\tr\ttaxon\tgenus\tAlpha\t60\tdirect\n"
            "b\tr\ttaxon\tgenus\tBeta\t60\tdirect\n"
        )


def test_counts_have_no_universal_upper_bound() -> None:
    report = hierarchy(
        "r\t\troot\t\tRoot\t0\tdirect\n"
        "a\tr\ttaxon\tgenus\tAlpha\t1000\tdirect\n"
        "b\tr\ttaxon\tgenus\tBeta\t2000\tdirect\n",
        units="count",
    )
    assert report.nodes[0].total == 3000.0


def test_hierarchy_order_is_parent_before_child() -> None:
    report = hierarchy(
        "a\td\ttaxon\tgenus\tAlpha\t40\tdirect\n"
        "d\tr\ttaxon\tdomain\tBacteria\t0\tdirect\n"
        "r\t\troot\t\tRoot\t0\tdirect\n"
    )

    assert [item.node_id for item in report.nodes] == ["r", "d", "a"]
    assert [node.node_id for node in report.profile.nodes] == ["a", "d", "r"]


def test_compact_duplicate_lineages_aggregate_without_modifying_observations() -> None:
    profile = parse_taxonomy_abundance(
        "# schema_version=1.0\n"
        "# ranks=domain,genus\n"
        "# units=percent\n"
        "# denominator=supplied_features\n"
        "# completeness=subset\n"
        "domain\tgenus\tabundance\n"
        "Bacteria\tAlpha\t10\n"
        "Bacteria\tAlpha\t20\n"
    )
    original = profile.observations
    report = build_hierarchy(
        profile,
        policy=ReconciliationPolicy(absent_direct_is_zero=True),
    )

    assert report.profile is profile
    assert profile.observations == original
    assert report.nodes[0].total == 30.0

    alpha = next(node for node in profile.nodes if node.label == "Alpha")
    abundance = next(item for item in report.nodes if item.node_id == alpha.node_id)
    assert abundance.direct == 0.0
    assert abundance.total == 30.0


@pytest.mark.parametrize("tolerance", [True, -1, float("nan"), float("inf")])
def test_invalid_reconciliation_tolerance_is_rejected(tolerance: float) -> None:
    with pytest.raises(ValueError, match="finite and non-negative"):
        ReconciliationPolicy(
            absent_direct_is_zero=False,
            tolerance=tolerance,
        )
