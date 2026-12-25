"""Sunburst data, inherited colors, and presentation-only theme bindings."""

import sys

import pytest
from workflow_coda.errors import RenderError
from workflow_coda.theme import DEFAULT_THEME_PAIR

from coda_bio_plugin.community.hierarchy import (
    HierarchyAbundance,
    ReconciliationPolicy,
    build_hierarchy,
)
from coda_bio_plugin.taxonomy.abundance_parser import parse_taxonomy_abundance
from coda_bio_plugin.taxonomy.figures import (
    _references,
    build_sunburst,
    sunburst_unavailable_message,
)
from coda_bio_plugin.taxonomy.nodes_parser import parse_taxonomy_nodes

COMPONENT = "bio.taxonomy_sunburst"

METADATA = (
    "# schema_version=1.0\n"
    "# ranks=domain,genus\n"
    "# units=percent\n"
    "# denominator=supplied_features\n"
    "# completeness=subset\n"
)


def compact(body: str) -> HierarchyAbundance:
    profile = parse_taxonomy_abundance(
        METADATA + "feature_id\tdomain\tgenus\tabundance\n" + body
    )
    return build_hierarchy(
        profile,
        policy=ReconciliationPolicy(absent_direct_is_zero=True),
    )


def explicit(body: str) -> HierarchyAbundance:
    profile = parse_taxonomy_nodes(
        METADATA
        + "node_id\tparent_id\tnode_kind\trank\tname\tabundance\tvalue_kind\n"
        + body
    )
    return build_hierarchy(
        profile,
        policy=ReconciliationPolicy(absent_direct_is_zero=False),
    )


def test_sunburst_uses_non_overlapping_direct_values() -> None:
    report = explicit(
        "r\t\troot\t\tRoot\t100\tclade\n"
        "a\tr\ttaxon\tgenus\tAlpha\t40\tdirect\n"
        "b\tr\ttaxon\tgenus\tBeta\t40\tdirect\n"
    )
    figure, description, _binding = build_sunburst(
        DEFAULT_THEME_PAIR,
        report,
        color_rank="genus",
    )
    payload = figure.to_plotly_json()
    trace = payload["data"][0]

    assert trace["type"] == "sunburst"
    assert trace["branchvalues"] == "remainder"
    assert trace["sort"] is False
    assert list(trace["ids"]) == ["r", "a", "b"]
    assert list(trace["parents"]) == ["", "r", "r"]
    assert list(trace["values"]) == [20.0, 40.0, 40.0]
    assert sum(trace["values"]) == 100.0

    root_data = trace["customdata"][0]
    assert root_data[2] == "20.0"
    assert root_data[3] == "Residual not resolved into supplied children"
    assert root_data[4] == "100.0"
    assert root_data[5] == "100.0"
    assert "non-overlapping direct abundance" in description


def test_compact_structural_nodes_do_not_add_mass() -> None:
    report = compact("f1\tBacteria\tAlpha\t10\nf2\tBacteria\tAlpha\t20\n")
    figure, _description, _binding = build_sunburst(
        DEFAULT_THEME_PAIR,
        report,
        color_rank="domain",
    )
    trace = figure.to_plotly_json()["data"][0]
    nodes = {node.node_id: node for node in report.profile.nodes}

    assert sum(trace["values"]) == 30.0

    for node_id, value, customdata in zip(
        trace["ids"],
        trace["values"],
        trace["customdata"],
        strict=True,
    ):
        if nodes[node_id].kind in ("root", "taxon"):
            assert value == 0.0
            assert customdata[3] == "Structural zero"
        else:
            assert customdata[3] == "Reported direct abundance"


def test_selected_rank_colors_are_inherited_by_descendants() -> None:
    report = compact(
        "f1\tBacteria\tAlpha\t10\nf2\tBacteria\tBeta\t20\nf3\tArchaea\tGamma\t30\n"
    )
    refs = _references(
        DEFAULT_THEME_PAIR,
        report,
        color_rank="domain",
    )
    by_id = {
        item.node_id: reference
        for item, reference in zip(report.nodes, refs, strict=True)
    }
    nodes = {node.node_id: node for node in report.profile.nodes}

    assert by_id["root"] == "muted"
    domains = [node for node in report.profile.nodes if node.rank == "domain"]
    assert [by_id[node.node_id] for node in domains] == [
        "series-1",
        "series-2",
    ]

    for node in report.profile.nodes:
        if node.kind in ("root",) or node.rank == "domain":
            continue
        assert node.parent_id is not None
        assert by_id[node.node_id] == by_id[node.parent_id]
        assert node.node_id in nodes


def test_branches_without_selected_rank_remain_muted() -> None:
    report = compact("f1\tBacteria\t\t10\nf2\tBacteria\tAlpha\t20\n")
    refs = _references(
        DEFAULT_THEME_PAIR,
        report,
        color_rank="genus",
    )
    by_id = {
        item.node_id: reference
        for item, reference in zip(report.nodes, refs, strict=True)
    }

    missing_rank_feature = next(
        node for node in report.profile.nodes if node.feature_id == "f1"
    )
    assigned_feature = next(
        node for node in report.profile.nodes if node.feature_id == "f2"
    )

    assert by_id[missing_rank_feature.node_id] == "muted"
    assert by_id[assigned_feature.node_id] == "series-1"


def test_explicit_unknown_taxonomy_uses_muted_color() -> None:
    report = explicit(
        "r\t\troot\t\tRoot\t0\tdirect\n"
        "u\tr\tunknown\tgenus\tUnknown\t10\tdirect\n"
        "a\tr\ttaxon\tgenus\tAlpha\t20\tdirect\n"
    )
    refs = _references(
        DEFAULT_THEME_PAIR,
        report,
        color_rank="genus",
    )

    assert refs == ("muted", "muted", "series-1")


def test_labels_are_escaped_in_plotly_payload() -> None:
    report = compact("f1\tBacteria\tAlpha <taxon>&\t10\n")
    figure, _description, _binding = build_sunburst(
        DEFAULT_THEME_PAIR,
        report,
        color_rank="genus",
    )
    trace = figure.to_plotly_json()["data"][0]

    assert "Alpha &lt;taxon&gt;&amp;" in trace["labels"]
    assert "Alpha <taxon>&" not in trace["labels"]


def test_theme_bindings_cover_both_modes_without_data_updates() -> None:
    report = compact("f1\tBacteria\tAlpha\t10\nf2\tArchaea\tBeta\t20\n")
    figure, _description, binding = build_sunburst(
        DEFAULT_THEME_PAIR,
        report,
        color_rank="domain",
    )
    refs = _references(
        DEFAULT_THEME_PAIR,
        report,
        color_rank="domain",
    )
    trace = figure.to_plotly_json()["data"][0]

    assert set(binding.light.layout) == set(binding.dark.layout)
    assert len(binding.light.traces) == len(binding.dark.traces) == 1
    assert set(binding.light.traces[0]) == set(binding.dark.traces[0])

    for theme, style in (
        (DEFAULT_THEME_PAIR.light, binding.light),
        (DEFAULT_THEME_PAIR.dark, binding.dark),
    ):
        updates = style.traces[0]
        colors = [theme.resolve_color(COMPONENT, reference) for reference in refs]

        assert updates["marker.colors"] == colors
        assert updates["marker.line.color"] == theme.colors["surface"]
        assert updates["insidetextfont.color"] == [
            theme.text_on(color) for color in colors
        ]
        assert updates["insidetextfont.family"] == theme.font_body
        assert updates["outsidetextfont.family"] == theme.font_body
        assert not {
            "ids",
            "labels",
            "parents",
            "values",
            "customdata",
            "visible",
            "level",
            "maxdepth",
            "branchvalues",
        }.intersection(updates)
        assert not any(
            key.endswith((".range", ".autorange", ".categoryarray"))
            for key in style.layout
        )

    assert list(trace["marker"]["colors"]) == binding.light.traces[0]["marker.colors"]


def test_missing_direct_value_makes_complete_sunburst_unavailable() -> None:
    report = compact("f1\tBacteria\tAlpha\t\n")
    message = sunburst_unavailable_message(COMPONENT, report)

    assert message is not None
    assert "unavailable direct or clade abundance" in message
    assert "bio.taxonomy_table" in message

    with pytest.raises(ValueError, match="established hierarchy abundance"):
        build_sunburst(DEFAULT_THEME_PAIR, report, color_rank="genus")


def test_zero_mass_is_not_a_drawable_sunburst() -> None:
    report = compact("f1\tBacteria\tAlpha\t0\n")

    assert sunburst_unavailable_message(COMPONENT, report) is None
    with pytest.raises(ValueError, match="positive direct mass"):
        build_sunburst(DEFAULT_THEME_PAIR, report, color_rank="genus")


def test_undeclared_color_rank_is_rejected() -> None:
    with pytest.raises(ValueError, match="not declared"):
        build_sunburst(
            DEFAULT_THEME_PAIR,
            compact("f1\tBacteria\tAlpha\t10\n"),
            color_rank="species",
        )


def test_missing_plotly_teaches(monkeypatch: pytest.MonkeyPatch) -> None:
    report = compact("f1\tBacteria\tAlpha\t10\n")
    for key in list(sys.modules):
        if key == "plotly" or key.startswith("plotly."):
            monkeypatch.delitem(sys.modules, key)
    monkeypatch.setitem(sys.modules, "plotly", None)

    with pytest.raises(RenderError, match="install plotly and build again") as caught:
        build_sunburst(
            DEFAULT_THEME_PAIR,
            report,
            color_rank="genus",
        )

    assert caught.value.__cause__ is not None
