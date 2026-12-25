"""Taxonomy TSV grammar and preservation of supplied observations."""

import pytest

from coda_bio_plugin.taxonomy.abundance_parser import (
    TaxonomyAbundanceParseError,
    parse_taxonomy_abundance,
)
from coda_bio_plugin.taxonomy.nodes_parser import (
    TaxonomyNodesParseError,
    parse_taxonomy_nodes,
)


def metadata() -> str:
    return (
        "# schema_version=1.0\n"
        "# ranks=domain,genus\n"
        "# units=percent\n"
        "# denominator=supplied_features\n"
        "# completeness=complete\n"
    )


def compact(body: str, *, features: bool = True) -> str:
    header = (
        "feature_id\tdomain\tgenus\tabundance\n"
        if features
        else "domain\tgenus\tabundance\n"
    )
    return metadata() + header + body


def explicit(body: str) -> str:
    return (
        metadata()
        + "node_id\tparent_id\tnode_kind\trank\tname\tabundance\tvalue_kind\n"
        + body
    )


def test_compact_preserves_source_text_missingness_and_zero() -> None:
    profile = parse_taxonomy_abundance(
        compact(
            "f1\tBacteria\tAlpha\t010.50\n"
            "f2\tBacteria\tAlpha\t\n"
            "f3\tBacteria\tBeta\t0\n"
        )
    )

    assert tuple(rank.key for rank in profile.ranks) == ("domain", "genus")
    assert profile.units == "percent"
    assert profile.denominator == "supplied_features"
    assert profile.completeness == "complete"
    assert profile.provenance.format == "bio.taxonomy_abundance"
    assert dict(profile.provenance.metadata)["schema_version"] == "1.0"

    assert [item.value for item in profile.observations] == [10.5, None, 0.0]
    assert [item.source_text for item in profile.observations] == [
        "010.50",
        "",
        "0",
    ]
    assert all(item.kind == "direct" for item in profile.observations)

    locations = [item.location for item in profile.observations]
    assert all(location is not None for location in locations)
    assert [location.line for location in locations if location is not None] == [
        7,
        8,
        9,
    ]
    assert [location.record_id for location in locations if location is not None] == [
        "f1",
        "f2",
        "f3",
    ]

    alpha = [node for node in profile.nodes if node.label == "Alpha"]
    assert len(alpha) == 1
    features = [node for node in profile.nodes if node.kind == "feature"]
    assert len(features) == 3
    assert features[0].parent_id == features[1].parent_id


def test_taxon_only_duplicate_lineages_keep_separate_source_records() -> None:
    profile = parse_taxonomy_abundance(
        compact(
            "Bacteria\tAlpha\t10\nBacteria\tAlpha\t20\n",
            features=False,
        )
    )

    records = [node for node in profile.nodes if node.kind == "record"]
    assert len(records) == 2
    assert records[0].parent_id == records[1].parent_id
    assert [item.value for item in profile.observations] == [10.0, 20.0]
    assert all(node.feature_id is None for node in records)


def test_reordered_columns_and_skipped_rank() -> None:
    profile = parse_taxonomy_abundance(
        metadata() + "abundance\tgenus\tfeature_id\tdomain\n25\tAlpha\tf1\t\n"
    )

    genus = next(node for node in profile.nodes if node.label == "Alpha")
    assert genus.rank == "genus"
    assert genus.parent_id == "root"
    assert not any(node.rank == "domain" for node in profile.nodes)
    assert profile.observations[0].value == 25.0


@pytest.mark.parametrize("newline", ["\n", "\r\n", "\r"])
def test_line_endings_and_quoted_multiline_fields(newline: str) -> None:
    text = (
        metadata() + "feature_id\tdomain\tgenus\tabundance\n"
        'f1\tBacteria\t"Alpha\nbeta"\t10\n'
        "f2\tBacteria\tGamma\t20\n"
    ).replace("\n", newline)

    profile = parse_taxonomy_abundance(text)

    assert any(node.label == f"Alpha{newline}beta" for node in profile.nodes)
    assert profile.observations[0].location is not None
    assert profile.observations[1].location is not None
    assert profile.observations[0].location.line == 8
    assert profile.observations[1].location.line == 9


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "missing required metadata"),
        (
            compact("").replace("# units=percent\n", ""),
            "missing required metadata",
        ),
        (
            compact("").replace("# units=percent", "# units"),
            "metadata must use",
        ),
        (
            compact("").replace("# units=percent", "# units="),
            "empty metadata value",
        ),
        (
            "# units=percent\n" + compact(""),
            "duplicate metadata key",
        ),
        (
            "# extra=value\n" + compact(""),
            "unknown metadata key",
        ),
        (
            compact("").replace("schema_version=1.0", "schema_version=2.0"),
            "unsupported schema_version",
        ),
        (
            compact("").replace("ranks=domain,genus", "ranks=domain,domain"),
            "duplicate keys",
        ),
        (
            compact("").replace("ranks=domain,genus", "ranks=domain,"),
            "nonempty",
        ),
        (
            compact("").replace("units=percent", "units=reads"),
            "units must be",
        ),
        (metadata(), "missing TSV header"),
        (
            metadata() + "domain\tgenus\tabundance\tabundance\n",
            "duplicate header",
        ),
        (
            metadata() + "domain\tgenus\tabundance\textra\n",
            "unknown columns",
        ),
        (
            compact("f1\tBacteria\tAlpha\n"),
            "expected 4 fields",
        ),
        (
            compact("\tBacteria\tAlpha\t10\n"),
            "feature_id must not be empty",
        ),
        (
            compact("f1\tBacteria\tAlpha\t10\nf1\tBacteria\tBeta\t20\n"),
            "duplicate feature_id",
        ),
        (
            compact("f1\tBacteria\tAlpha\tbad\n"),
            "invalid abundance",
        ),
        (
            compact("f1\tBacteria\tAlpha\t-1\n"),
            "finite and non-negative",
        ),
        (
            compact("f1\tBacteria\tAlpha\tnan\n"),
            "finite and non-negative",
        ),
    ],
)
def test_compact_grammar_errors(text: str, message: str) -> None:
    with pytest.raises(TaxonomyAbundanceParseError, match=message):
        parse_taxonomy_abundance(text)


def test_explicit_nodes_allow_children_before_parents_and_separate_constraints() -> (
    None
):
    profile = parse_taxonomy_nodes(
        explicit(
            "a\tr\ttaxon\tgenus\tAlpha\t10\tdirect\n"
            "r\t\troot\t\tRoot\t0\tdirect\n"
            "r\t\troot\t\tRoot\t10\tclade\n"
        )
    )

    assert [node.node_id for node in profile.nodes] == ["a", "r"]
    assert [(item.node_id, item.kind, item.value) for item in profile.observations] == [
        ("a", "direct", 10.0),
        ("r", "direct", 0.0),
        ("r", "clade", 10.0),
    ]


def test_structural_row_is_distinct_from_explicit_missing_observation() -> None:
    profile = parse_taxonomy_nodes(
        explicit("r\t\troot\t\tRoot\t\t\na\tr\ttaxon\tgenus\tAlpha\t\tdirect\n")
    )

    assert len(profile.nodes) == 2
    assert len(profile.observations) == 1
    observation = profile.observations[0]
    assert observation.node_id == "a"
    assert observation.kind == "direct"
    assert observation.value is None
    assert observation.source_text == ""


def test_optional_identity_and_reported_count_are_preserved() -> None:
    profile = parse_taxonomy_nodes(
        metadata() + "node_id\tparent_id\tnode_kind\trank\tname\tabundance\tvalue_kind"
        "\ttaxon_id\ttaxonomy_namespace\treported_count\n"
        "r\t\troot\t\tRoot\t\t\t\t\t\n"
        "a\tr\ttaxon\tgenus\tAlpha\t010.50\tdirect\t123\texample\t7\n"
    )

    node = next(node for node in profile.nodes if node.node_id == "a")
    assert node.taxon_id == "123"
    assert node.taxonomy_namespace == "example"
    observation = profile.observations[0]
    assert observation.source_text == "010.50"
    assert observation.reported_count == 7
    assert observation.location is not None
    assert observation.location.record_id == "a"
    assert observation.location.line == 8


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (
            "r\t\troot\t\tRoot\t0\tdirect\nr\t\troot\t\tDifferent\t10\tclade\n",
            "conflicting definition",
        ),
        (
            "r\t\troot\t\tRoot\t0\tdirect\nr\t\troot\t\tRoot\t0\tdirect\n",
            "duplicate 'direct' observation",
        ),
        ("r\t\troot\t\tRoot\t10\t\n", "require value_kind"),
        ("r\t\troot\t\tRoot\t10\tunknown\n", "value_kind must be"),
        ("r\t\twrong\t\tRoot\t0\tdirect\n", "node_kind must be"),
        ("r\t\troot\t\tRoot\tinf\tdirect\n", "finite and non-negative"),
        ("r\t\troot\t\tRoot\tbad\tdirect\n", "invalid abundance"),
        ("r\t\troot\n", "expected 7 fields"),
    ],
)
def test_explicit_grammar_errors(body: str, message: str) -> None:
    with pytest.raises(TaxonomyNodesParseError, match=message):
        parse_taxonomy_nodes(explicit(body))


def test_empty_formats_retain_a_root_without_observations() -> None:
    for profile in (
        parse_taxonomy_abundance(compact("")),
        parse_taxonomy_nodes(explicit("")),
    ):
        assert len(profile.nodes) == 1
        assert profile.nodes[0].kind == "root"
        assert profile.observations == ()
