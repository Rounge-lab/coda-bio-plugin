"""Shared community contracts validate without transforming profiles."""

from dataclasses import replace

import pytest

from coda_bio_plugin.community.model import (
    AbundanceObservation,
    IdentifiedProfile,
    ProfileProvenance,
    SourceLocation,
    TaxonomyCollection,
    TaxonomyNode,
    TaxonomyProfile,
    TaxonomyRank,
)
from coda_bio_plugin.community.validation import (
    CommunityValidationError,
    validate_collection,
    validate_profile,
)


def root() -> TaxonomyNode:
    return TaxonomyNode(
        node_id="root",
        parent_id=None,
        label="Profile root",
        kind="root",
    )


def taxon(
    node_id: str = "alpha",
    *,
    parent_id: str = "root",
    rank: str | None = "genus",
) -> TaxonomyNode:
    return TaxonomyNode(
        node_id=node_id,
        parent_id=parent_id,
        label=node_id.capitalize(),
        kind="taxon",
        rank=rank,
    )


def observation(
    node_id: str = "alpha",
    *,
    value: float | None = 40.0,
) -> AbundanceObservation:
    return AbundanceObservation(
        node_id=node_id,
        kind="direct",
        value=value,
        source_text="" if value is None else str(value),
        location=SourceLocation(line=1, record_id=node_id),
    )


def profile() -> TaxonomyProfile:
    return TaxonomyProfile(
        ranks=(
            TaxonomyRank(key="domain", label="Domain"),
            TaxonomyRank(key="genus", label="Genus"),
        ),
        nodes=(root(), taxon()),
        observations=(observation(),),
        units="percent",
        denominator="supplied_features",
        completeness="subset",
        provenance=ProfileProvenance(format="fixture"),
    )


def test_validation_does_not_modify_profile_or_fill_missing_values() -> None:
    supplied = replace(
        profile(),
        observations=(observation(value=None),),
    )
    before = replace(supplied)

    validate_profile(supplied)
    assert supplied == before
    assert supplied.observations[0].value is None
    assert supplied.observations[0].source_text == ""


def test_empty_profile_requires_only_a_root() -> None:
    supplied = replace(profile(), nodes=(root(),), observations=())

    validate_profile(supplied)
    assert supplied.nodes == (root(),)
    assert supplied.observations == ()


@pytest.mark.parametrize(
    ("nodes", "message"),
    [
        ((), "requires a root node"),
        ((taxon(),), "exactly one root"),
        (
            (
                root(),
                replace(root(), node_id="other"),
            ),
            "exactly one root",
        ),
        ((root(), taxon(), taxon()), "duplicate node_id"),
        (
            (root(), replace(taxon(), parent_id=None)),
            "requires a parent",
        ),
        (
            (root(), taxon(parent_id="absent")),
            "unknown parent",
        ),
        (
            (replace(root(), parent_id="alpha"), taxon()),
            "must not have a parent",
        ),
        (
            (
                root(),
                taxon("alpha", parent_id="beta"),
                taxon("beta", parent_id="alpha"),
            ),
            "cycle",
        ),
        (
            (root(), taxon("alpha", parent_id="alpha")),
            "cycle",
        ),
    ],
)
def test_invalid_hierarchy_structure(
    nodes: tuple[TaxonomyNode, ...],
    message: str,
) -> None:
    supplied = replace(profile(), nodes=nodes, observations=())

    with pytest.raises(CommunityValidationError, match=message):
        validate_profile(supplied)


@pytest.mark.parametrize("terminal_kind", ["feature", "record"])
def test_terminal_nodes_cannot_be_parents(terminal_kind: str) -> None:
    terminal = (
        TaxonomyNode(
            node_id="terminal",
            parent_id="root",
            label="Feature",
            kind="feature",
            feature_id="f1",
        )
        if terminal_kind == "feature"
        else TaxonomyNode(
            node_id="terminal",
            parent_id="root",
            label="Source record",
            kind="record",
        )
    )
    supplied = replace(
        profile(),
        nodes=(root(), terminal, taxon(parent_id="terminal")),
        observations=(),
    )

    with pytest.raises(CommunityValidationError, match="terminal record or feature"):
        validate_profile(supplied)


def test_parent_after_child_and_skipped_ranks_are_valid() -> None:
    supplied = replace(
        profile(),
        nodes=(
            taxon("alpha", parent_id="domain"),
            taxon("domain", rank="domain"),
            root(),
        ),
        observations=(observation(),),
    )

    validate_profile(supplied)
    assert [node.node_id for node in supplied.nodes] == [
        "alpha",
        "domain",
        "root",
    ]


def test_rank_order_is_checked_through_unranked_nodes() -> None:
    supplied = replace(
        profile(),
        nodes=(
            root(),
            taxon("ancestor", rank="genus"),
            taxon("bridge", parent_id="ancestor", rank=None),
            taxon("descendant", parent_id="bridge", rank="domain"),
        ),
        observations=(),
    )

    with pytest.raises(CommunityValidationError, match="nearest ranked ancestor"):
        validate_profile(supplied)


def test_same_rank_cannot_repeat_along_one_branch() -> None:
    supplied = replace(
        profile(),
        nodes=(
            root(),
            taxon("ancestor"),
            taxon("descendant", parent_id="ancestor"),
        ),
        observations=(),
    )

    with pytest.raises(CommunityValidationError, match="does not follow"):
        validate_profile(supplied)


@pytest.mark.parametrize(
    ("ranks", "message"),
    [
        (
            (TaxonomyRank(key="Genus", label="Genus"),),
            "lowercase snake_case",
        ),
        (
            (TaxonomyRank(key="genus-name", label="Genus"),),
            "lowercase snake_case",
        ),
        (
            (TaxonomyRank(key="genus", label="  "),),
            "visible text",
        ),
        (
            (
                TaxonomyRank(key="genus", label="Genus"),
                TaxonomyRank(key="genus", label="Repeated"),
            ),
            "duplicate rank key",
        ),
    ],
)
def test_invalid_rank_vocabulary(
    ranks: tuple[TaxonomyRank, ...],
    message: str,
) -> None:
    with pytest.raises(CommunityValidationError, match=message):
        validate_profile(replace(profile(), ranks=ranks))


def test_node_cannot_name_undeclared_rank() -> None:
    supplied = replace(
        profile(),
        nodes=(root(), taxon(rank="species")),
    )

    with pytest.raises(CommunityValidationError, match="undeclared rank"):
        validate_profile(supplied)


def test_taxon_id_without_namespace_is_allowed() -> None:
    supplied = replace(
        profile(),
        nodes=(root(), replace(taxon(), taxon_id="123")),
    )
    validate_profile(supplied)


def test_namespace_requires_taxon_id() -> None:
    supplied = replace(
        profile(),
        nodes=(
            root(),
            replace(taxon(), taxonomy_namespace="example"),
        ),
    )

    with pytest.raises(CommunityValidationError, match="namespace without a taxon_id"):
        validate_profile(supplied)


@pytest.mark.parametrize(
    ("node", "message"),
    [
        (
            replace(root(), rank="domain"),
            "root node.*must not carry",
        ),
        (
            replace(taxon(), feature_id="f1"),
            "feature_id requires",
        ),
        (
            TaxonomyNode(
                node_id="alpha",
                parent_id="root",
                label="Feature",
                kind="feature",
            ),
            "requires feature_id",
        ),
        (
            TaxonomyNode(
                node_id="alpha",
                parent_id="root",
                label="Feature",
                kind="feature",
                feature_id="f1",
                rank="genus",
            ),
            "must not carry a taxonomic rank",
        ),
        (
            TaxonomyNode(
                node_id="alpha",
                parent_id="root",
                label="Feature",
                kind="feature",
                feature_id="f1",
                taxon_id="123",
            ),
            "must not carry taxonomic identity",
        ),
        (
            TaxonomyNode(
                node_id="alpha",
                parent_id="root",
                label="Record",
                kind="record",
                rank="genus",
            ),
            "record node.*must not carry",
        ),
        (
            replace(taxon(), label="  "),
            "visible text",
        ),
    ],
)
def test_node_field_contracts(node: TaxonomyNode, message: str) -> None:
    supplied = replace(profile(), nodes=(root(), node), observations=())

    with pytest.raises(CommunityValidationError, match=message):
        validate_profile(supplied)


def test_direct_and_clade_observations_can_coexist() -> None:
    direct = observation()
    supplied = replace(
        profile(),
        observations=(direct, replace(direct, kind="clade")),
    )

    validate_profile(supplied)


def test_duplicate_observation_kind_is_rejected() -> None:
    supplied = replace(
        profile(),
        observations=(observation(), observation()),
    )

    with pytest.raises(CommunityValidationError, match="duplicate 'direct'"):
        validate_profile(supplied)


def test_observation_requires_an_existing_node() -> None:
    supplied = replace(
        profile(),
        observations=(observation("absent"),),
    )

    with pytest.raises(CommunityValidationError, match="unknown node"):
        validate_profile(supplied)


@pytest.mark.parametrize("value", [True, -1, float("nan"), float("inf")])
def test_invalid_observation_values(value: float) -> None:
    supplied = replace(
        profile(),
        observations=(observation(value=value),),
    )

    with pytest.raises(CommunityValidationError):
        validate_profile(supplied)


@pytest.mark.parametrize(
    ("units", "value"),
    [
        ("fraction", 1.01),
        ("percent", 100.01),
    ],
)
def test_individual_observation_bounds(units: str, value: float) -> None:
    supplied = replace(
        profile(),
        units=units,  # type: ignore[arg-type]
        observations=(observation(value=value),),
    )

    with pytest.raises(CommunityValidationError, match="value exceeds"):
        validate_profile(supplied)

    validate_profile(supplied, bound_tolerance=0.02)
    assert supplied.observations[0].value == value


def test_validation_does_not_reconcile_cumulative_mass() -> None:
    supplied = replace(
        profile(),
        nodes=(root(), taxon("alpha"), taxon("beta")),
        observations=(
            observation("alpha", value=60),
            observation("beta", value=60),
        ),
    )

    # Each observation is within bounds. The hierarchy layer checks the sum.
    validate_profile(supplied)


@pytest.mark.parametrize("count", [True, -1, 1.5])
def test_reported_count_requires_a_non_negative_integer(count: float) -> None:
    supplied = replace(
        profile(),
        observations=(
            replace(
                observation(),
                reported_count=count,  # type: ignore[arg-type]
            ),
        ),
    )

    with pytest.raises(CommunityValidationError, match="reported_count"):
        validate_profile(supplied)


@pytest.mark.parametrize("line", [True, 0, -1, 1.5])
def test_source_line_requires_a_positive_integer(line: float) -> None:
    supplied = replace(
        profile(),
        observations=(
            replace(
                observation(),
                location=SourceLocation(
                    line=line,  # type: ignore[arg-type]
                ),
            ),
        ),
    )

    with pytest.raises(CommunityValidationError, match="source line"):
        validate_profile(supplied)


def test_repeated_provenance_metadata_keys_are_allowed() -> None:
    supplied = replace(
        profile(),
        provenance=ProfileProvenance(
            format="fixture",
            metadata=(("database", "first"), ("database", "second")),
        ),
    )

    validate_profile(supplied)
    assert len(supplied.provenance.metadata) == 2


@pytest.mark.parametrize("tolerance", [True, -1, float("nan"), float("inf")])
def test_invalid_bound_tolerance(tolerance: float) -> None:
    with pytest.raises(CommunityValidationError, match="bound tolerance"):
        validate_profile(profile(), bound_tolerance=tolerance)


def test_empty_collection_is_valid() -> None:
    validate_collection(TaxonomyCollection(profiles=()))


def test_collection_preserves_member_order_and_identity() -> None:
    first = IdentifiedProfile(profile_id="a", profile=profile(), label="Profile A")
    second = IdentifiedProfile(profile_id="b", profile=profile())
    collection = TaxonomyCollection(profiles=(second, first))

    validate_collection(collection)
    assert collection.profiles == (second, first)


def test_duplicate_collection_identity_is_rejected() -> None:
    item = IdentifiedProfile(profile_id="a", profile=profile())

    with pytest.raises(
        CommunityValidationError, match="duplicate collection profile_id"
    ):
        validate_collection(TaxonomyCollection(profiles=(item, item)))


def test_collection_member_failure_retains_profile_identity_and_cause() -> None:
    invalid = replace(
        profile(),
        nodes=(root(), taxon(parent_id="absent")),
    )
    collection = TaxonomyCollection(
        profiles=(IdentifiedProfile(profile_id="sample-a", profile=invalid),),
    )

    with pytest.raises(
        CommunityValidationError,
        match="Collection profile 'sample-a'.*unknown parent",
    ) as caught:
        validate_collection(collection)

    assert isinstance(caught.value.__cause__, CommunityValidationError)


def test_collection_bound_tolerance_applies_to_members() -> None:
    supplied = replace(
        profile(),
        observations=(observation(value=100.01),),
    )
    collection = TaxonomyCollection(
        profiles=(IdentifiedProfile(profile_id="a", profile=supplied),),
    )

    with pytest.raises(CommunityValidationError, match="value exceeds"):
        validate_collection(collection)

    validate_collection(collection, bound_tolerance=0.02)
