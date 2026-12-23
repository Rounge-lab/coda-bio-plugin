"""Plugin-owned taxonomy TSV parsing and metadata grammar."""

import pytest

from coda_bio_plugin.community.validation import CommunityValidationError
from coda_bio_plugin.taxonomy.abundance_parser import (
    TaxonomyAbundanceParseError,
    parse_taxonomy_abundance,
)
from coda_bio_plugin.taxonomy.nodes_parser import (
    TaxonomyNodesParseError,
    parse_taxonomy_nodes,
)


def metadata(*, newline: str = "\n") -> str:
    return newline.join(
        (
            "# schema_version=1.0",
            "# ranks=domain,genus,species",
            "# units=fraction",
            "# denominator=supplied_features",
            "# completeness=subset",
            "",
        )
    )


def compact(body: str) -> str:
    return metadata() + "domain\tgenus\tspecies\tabundance\n" + body


def explicit(body: str) -> str:
    return (
        metadata()
        + "node_id\tparent_id\tnode_kind\trank\tname\tabundance\tvalue_kind\n"
        + body
    )


def test_compact_preserves_source_values_and_duplicate_lineages() -> None:
    profile = parse_taxonomy_abundance(
        compact("Bacteria\tBlautia\t\t 0.12 \nBacteria\tBlautia\t\t0.23\n")
    )

    assert profile.units == "fraction"
    assert profile.denominator == "supplied_features"
    assert profile.completeness == "subset"
    assert [rank.key for rank in profile.ranks] == [
        "domain",
        "genus",
        "species",
    ]
    assert len([node for node in profile.nodes if node.rank == "genus"]) == 1
    assert len([node for node in profile.nodes if node.kind == "record"]) == 2
    assert [item.value for item in profile.observations] == [0.12, 0.23]
    assert profile.observations[0].source_text == " 0.12 "
    assert profile.observations[0].location is not None
    assert profile.observations[0].location.line == 7


def test_compact_reordered_columns_and_explicit_features() -> None:
    profile = parse_taxonomy_abundance(
        metadata()
        + "abundance\tspecies\tfeature_id\tgenus\tdomain\n"
        + "0.4\t\tASV_1\tBlautia\tBacteria\n"
    )

    feature = next(node for node in profile.nodes if node.kind == "feature")
    assert feature.feature_id == "ASV_1"
    assert feature.label == "ASV_1"
    assert profile.observations[0].node_id == feature.node_id


def test_missing_values_and_literal_taxonomy_are_distinct() -> None:
    profile = parse_taxonomy_abundance(compact("NA\tUnknown\tO\t\n"))

    assert [node.label for node in profile.nodes if node.kind == "taxon"] == [
        "NA",
        "Unknown",
        "O",
    ]
    assert profile.observations[0].value is None
    assert profile.observations[0].source_text == ""


@pytest.mark.parametrize("newline", ["\n", "\r\n", "\r"])
def test_metadata_accepts_ordinary_line_endings(newline: str) -> None:
    text = (
        metadata(newline=newline)
        + f"domain\tgenus\tspecies\tabundance{newline}"
        + f"Bacteria\tBlautia\t\t0.2{newline}"
    )
    profile = parse_taxonomy_abundance(text)
    assert profile.observations[0].value == 0.2


def test_quoted_labels_and_unicode_line_separator_are_preserved() -> None:
    label = "Blautia\u2028literal"
    profile = parse_taxonomy_abundance(compact(f'Bacteria\t"{label}"\t\t0.2\n'))
    assert next(node.label for node in profile.nodes if node.rank == "genus") == label


def test_quoted_multiline_field_is_not_rewritten() -> None:
    profile = parse_taxonomy_abundance(
        compact('Bacteria\t"Blautia\r\nliteral"\t\t0.2\n')
    )
    assert next(node.label for node in profile.nodes if node.rank == "genus") == (
        "Blautia\r\nliteral"
    )


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (compact("Bacteria\tBlautia\t0.2\n"), "expected 4 fields"),
        (compact("Bacteria\tBlautia\t\tnan\n"), "finite"),
        (compact("Bacteria\tBlautia\t\t-0.1\n"), "non-negative"),
        (compact("Bacteria\tBlautia\t\t1.1\n"), "exceeds"),
        (
            compact("").replace("abundance\n", "extra\n"),
            "invalid header",
        ),
        (
            compact("").replace("# units=fraction", "# units=relative"),
            "units",
        ),
        (
            compact("").replace("# schema_version=1.0", "# schema_version=2.0"),
            "unsupported schema_version",
        ),
        (
            compact("").replace("# units=fraction\n", ""),
            "missing required metadata",
        ),
        (
            compact("").replace(
                "# units=fraction\n",
                "# units=fraction\n# units=fraction\n",
            ),
            "duplicate metadata",
        ),
        (
            compact("").replace("# units=fraction", "# unit=fraction"),
            "unknown metadata",
        ),
    ],
)
def test_compact_invalid_input(text: str, message: str) -> None:
    with pytest.raises(
        (TaxonomyAbundanceParseError, CommunityValidationError),
        match=message,
    ):
        parse_taxonomy_abundance(text)


def test_duplicate_feature_identity_is_rejected() -> None:
    text = (
        metadata()
        + "feature_id\tdomain\tgenus\tspecies\tabundance\n"
        + "ASV_1\tBacteria\tBlautia\t\t0.1\n"
        + "ASV_1\tBacteria\tBlautia\t\t0.2\n"
    )
    with pytest.raises(TaxonomyAbundanceParseError, match="duplicate feature_id"):
        parse_taxonomy_abundance(text)


def test_both_header_only_formats_produce_root_only_profiles() -> None:
    for profile in (
        parse_taxonomy_abundance(compact("")),
        parse_taxonomy_nodes(explicit("")),
    ):
        assert len(profile.nodes) == 1
        assert profile.nodes[0].kind == "root"
        assert profile.observations == ()


def test_explicit_nodes_allow_children_before_parents() -> None:
    profile = parse_taxonomy_nodes(
        explicit(
            "g\td\ttaxon\tgenus\tBlautia\t0.2\tclade\n"
            "d\tr\ttaxon\tdomain\tBacteria\t0.2\tclade\n"
            "r\t\troot\t\tAll\t0.2\tclade\n"
        )
    )
    assert [node.node_id for node in profile.nodes] == ["g", "d", "r"]


def test_structural_missing_and_paired_observations_are_distinct() -> None:
    profile = parse_taxonomy_nodes(
        explicit(
            "r\t\troot\t\tAll\t\t\n"
            "d\tr\ttaxon\tdomain\tBacteria\t\tclade\n"
            "d\tr\ttaxon\tdomain\tBacteria\t0.1\tdirect\n"
        )
    )
    assert len(profile.nodes) == 2
    assert len(profile.observations) == 2
    assert profile.observations[0].kind == "clade"
    assert profile.observations[0].value is None
    assert profile.observations[1].kind == "direct"
    assert profile.observations[1].value == 0.1


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (
            "r\t\troot\t\tAll\t0.2\t\n",
            "require value_kind",
        ),
        (
            "r\t\troot\t\tAll\t0.2\tclade\nr\t\troot\t\tAll\t0.3\tclade\n",
            "duplicate",
        ),
        (
            "r\t\troot\t\tAll\t0.2\tclade\nr\t\troot\t\tDifferent\t0.1\tdirect\n",
            "conflicting definition",
        ),
        (
            "r\t\troot\t\tAll\t\t\nd\tmissing\ttaxon\tdomain\tBacteria\t0.2\tclade\n",
            "unknown parent",
        ),
        (
            "r\t\troot\t\tAll\t\t\n"
            "g\tr\ttaxon\tgenus\tBlautia\t\t\n"
            "d\tg\ttaxon\tdomain\tBacteria\t\t\n",
            "does not follow",
        ),
        (
            "r\t\troot\t\tAll\t\t\na\tb\ttaxon\t\tA\t\t\nb\ta\ttaxon\t\tB\t\t\n",
            "cycle",
        ),
    ],
)
def test_explicit_invalid_input(body: str, message: str) -> None:
    with pytest.raises(
        (TaxonomyNodesParseError, CommunityValidationError),
        match=message,
    ):
        parse_taxonomy_nodes(explicit(body))
