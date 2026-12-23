"""Shared community profile invariants independent of input formats."""

from dataclasses import FrozenInstanceError, replace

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


def profile() -> TaxonomyProfile:
    return TaxonomyProfile(
        ranks=(
            TaxonomyRank(key="domain", label="Domain"),
            TaxonomyRank(key="genus", label="Genus"),
        ),
        nodes=(
            TaxonomyNode(
                node_id="root",
                parent_id=None,
                label="All",
                kind="root",
            ),
            TaxonomyNode(
                node_id="bacteria",
                parent_id="root",
                label="Bacteria",
                kind="taxon",
                rank="domain",
            ),
        ),
        observations=(
            AbundanceObservation(
                node_id="bacteria",
                kind="direct",
                value=0.2,
            ),
        ),
        units="fraction",
        denominator="supplied_features",
        completeness="subset",
        provenance=ProfileProvenance(format="test.profile"),
    )


def test_contract_is_frozen() -> None:
    item = profile()
    with pytest.raises(FrozenInstanceError):
        item.units = "percent"  # type: ignore[misc]


def test_valid_profile_and_root_only_profile() -> None:
    item = profile()
    validate_profile(item)
    validate_profile(replace(item, nodes=item.nodes[:1], observations=()))


def test_input_node_order_is_not_hierarchy_order() -> None:
    item = profile()
    validate_profile(replace(item, nodes=tuple(reversed(item.nodes))))


@pytest.mark.parametrize(
    ("key", "message"),
    [
        ("Domain", "lowercase snake_case"),
        ("", "lowercase snake_case"),
        ("genus-name", "lowercase snake_case"),
    ],
)
def test_invalid_rank_keys(key: str, message: str) -> None:
    item = profile()
    with pytest.raises(CommunityValidationError, match=message):
        validate_profile(replace(item, ranks=(TaxonomyRank(key=key, label="Rank"),)))


def test_duplicate_rank_keys() -> None:
    item = profile()
    with pytest.raises(CommunityValidationError, match="duplicate rank"):
        validate_profile(replace(item, ranks=item.ranks + item.ranks[:1]))


def test_duplicate_node_ids() -> None:
    item = profile()
    with pytest.raises(CommunityValidationError, match="duplicate node_id"):
        validate_profile(replace(item, nodes=item.nodes + item.nodes[1:]))


def test_exactly_one_root_required() -> None:
    item = profile()
    extra = replace(item.nodes[0], node_id="second-root")
    with pytest.raises(CommunityValidationError, match="exactly one root"):
        validate_profile(replace(item, nodes=item.nodes + (extra,)))


def test_empty_node_sequence_is_invalid() -> None:
    with pytest.raises(CommunityValidationError, match="requires a root"):
        validate_profile(replace(profile(), nodes=(), observations=()))


def test_taxonomy_namespace_requires_external_id() -> None:
    item = profile()
    node = replace(item.nodes[1], taxonomy_namespace="ncbi")
    with pytest.raises(CommunityValidationError, match="without a taxon_id"):
        validate_profile(replace(item, nodes=(item.nodes[0], node)))


def test_external_identity_does_not_require_namespace() -> None:
    item = profile()
    node = replace(item.nodes[1], taxon_id="2")
    validate_profile(replace(item, nodes=(item.nodes[0], node)))


@pytest.mark.parametrize("kind", ["feature", "record"])
def test_terminal_nodes_cannot_be_parents(kind: str) -> None:
    item = profile()
    terminal = TaxonomyNode(
        node_id="terminal",
        parent_id="root",
        label="Terminal",
        kind="feature" if kind == "feature" else "record",
        feature_id="ASV_1" if kind == "feature" else None,
    )
    child = replace(item.nodes[1], parent_id="terminal")
    with pytest.raises(CommunityValidationError, match="terminal"):
        validate_profile(replace(item, nodes=(item.nodes[0], terminal, child)))


def test_rank_order_checks_across_unranked_nodes() -> None:
    item = profile()
    genus = replace(item.nodes[1], node_id="genus", rank="genus")
    intermediate = TaxonomyNode(
        node_id="intermediate",
        parent_id="genus",
        label="Intermediate",
        kind="taxon",
    )
    domain = replace(item.nodes[1], parent_id="intermediate")
    with pytest.raises(CommunityValidationError, match="does not follow"):
        validate_profile(
            replace(
                item,
                nodes=(item.nodes[0], genus, intermediate, domain),
            )
        )


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -0.1])
def test_invalid_observation_values(value: float) -> None:
    item = profile()
    observation = replace(item.observations[0], value=value)
    with pytest.raises(CommunityValidationError):
        validate_profile(replace(item, observations=(observation,)))


def test_direct_and_clade_records_are_separate_constraints() -> None:
    item = profile()
    clade = replace(item.observations[0], kind="clade")
    validate_profile(replace(item, observations=item.observations + (clade,)))


def test_duplicate_observation_kind_is_invalid() -> None:
    item = profile()
    with pytest.raises(CommunityValidationError, match="duplicate"):
        validate_profile(replace(item, observations=item.observations * 2))


def test_unknown_observation_node_is_invalid() -> None:
    item = profile()
    observation = replace(item.observations[0], node_id="absent")
    with pytest.raises(CommunityValidationError, match="unknown node"):
        validate_profile(replace(item, observations=(observation,)))


def test_bound_tolerance_does_not_modify_source_value() -> None:
    item = profile()
    observation = replace(item.observations[0], value=1.001)
    item = replace(item, observations=(observation,))

    with pytest.raises(CommunityValidationError, match="exceeds"):
        validate_profile(item)

    validate_profile(item, bound_tolerance=0.002)
    assert item.observations[0].value == 1.001


@pytest.mark.parametrize("tolerance", [-1.0, float("nan"), float("inf")])
def test_invalid_bound_tolerance(tolerance: float) -> None:
    with pytest.raises(CommunityValidationError, match="tolerance"):
        validate_profile(profile(), bound_tolerance=tolerance)


@pytest.mark.parametrize("line", [0, -1])
def test_source_line_is_positive(line: int) -> None:
    item = profile()
    observation = replace(
        item.observations[0],
        location=SourceLocation(line=line),
    )
    with pytest.raises(CommunityValidationError, match="positive integer"):
        validate_profile(replace(item, observations=(observation,)))


def test_repeated_provenance_keys_are_preserved() -> None:
    item = profile()
    provenance = replace(
        item.provenance,
        metadata=(("source", "A"), ("source", "B")),
    )
    validate_profile(replace(item, provenance=provenance))


def test_empty_collection_is_valid() -> None:
    validate_collection(TaxonomyCollection(profiles=()))


def test_duplicate_collection_identity_is_invalid() -> None:
    member = IdentifiedProfile(profile_id="sample", profile=profile())
    with pytest.raises(CommunityValidationError, match="duplicate collection"):
        validate_collection(TaxonomyCollection(profiles=(member, member)))


def test_collection_error_identifies_member_and_retains_cause() -> None:
    member = IdentifiedProfile(
        profile_id="sample-A",
        profile=replace(profile(), nodes=()),
    )
    with pytest.raises(CommunityValidationError, match="sample-A") as caught:
        validate_collection(TaxonomyCollection(profiles=(member,)))

    assert isinstance(caught.value.__cause__, CommunityValidationError)
