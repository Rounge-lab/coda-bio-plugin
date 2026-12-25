"""Tool-independent community profiles and taxonomy identities.

Reported observations are preserved separately from derived hierarchy
and rank views. Constructing these contracts does not normalize values,
fill missing observations, or infer taxonomy.

Cross-record invariants belong to community.validation.
"""

from dataclasses import dataclass
from typing import Literal

type AbundanceUnit = Literal["fraction", "percent", "count"]

type AbundanceDenominator = Literal[
    "all_reads",
    "classified_reads",
    "profiled_organisms",
    "supplied_features",
    "unknown",
]

type ProfileCompleteness = Literal["complete", "subset", "unknown"]

type ObservationKind = Literal["direct", "clade"]

type NodeKind = Literal["root", "taxon", "feature", "record", "unknown"]


@dataclass(frozen=True, slots=True, kw_only=True)
class TaxonomyRank:
    """One named rank in a profile's explicitly ordered vocabulary."""

    key: str
    label: str


@dataclass(frozen=True, slots=True, kw_only=True)
class TaxonomyNode:
    """One local hierarchy identity.

    node_id is unique within a profile, not a cross-profile identifier.
    External taxonomic identity requires a compatible namespace.

    Missing ranks may be skipped in the hierarchy. Their absence does
    not require synthetic taxon nodes.
    """

    node_id: str
    parent_id: str | None
    label: str
    kind: NodeKind
    rank: str | None = None
    taxon_id: str | None = None
    taxonomy_namespace: str | None = None
    feature_id: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceLocation:
    """The source record responsible for a supplied observation."""

    line: int | None = None
    record_id: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class AbundanceObservation:
    """One reported abundance constraint on a taxonomy node.

    Direct observations describe non-overlapping mass assigned to the
    node itself. Clade observations include the node's descendants.

    None means explicitly unavailable, not zero. A missing observation
    is represented by the absence of a record.

    direct and clade observations on the same node are separate
    constraints; consumers must never add them together.
    """

    node_id: str
    kind: ObservationKind
    value: float | None
    source_text: str | None = None
    reported_count: int | None = None
    location: SourceLocation | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ProfileProvenance:
    """Source metadata preserved without manufacturing missing facts.

    Artifact addresses belong to the rendering layer. The same parsed
    profile may be consumed by a verifier before an artifact is registered.
    """

    format: str
    tool: str | None = None
    tool_version: str | None = None
    database: str | None = None
    database_version: str | None = None
    metadata: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class TaxonomyProfile:
    """One composition and its supplied taxonomy.

    Rank order is the order of ranks, not hierarchy depth. Intermediate
    unranked nodes and terminal feature nodes may also be present.

    units applies to observation.value. reported_count, when supplied,
    is auxiliary source data and does not change the profile's units.

    Completeness describes supplied profile coverage. It does not
    imply that every record has a complete taxonomic assignment.
    """

    ranks: tuple[TaxonomyRank, ...]
    nodes: tuple[TaxonomyNode, ...]
    observations: tuple[AbundanceObservation, ...]
    units: AbundanceUnit
    denominator: AbundanceDenominator
    completeness: ProfileCompleteness
    provenance: ProfileProvenance


@dataclass(frozen=True, slots=True, kw_only=True)
class IdentifiedProfile:
    """A logical profile identity supplied by a collection format."""

    profile_id: str
    profile: TaxonomyProfile
    label: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class TaxonomyCollection:
    """Multiple logical profiles carried by a collection input.

    This does not create manifest artifacts or dimension bindings.
    Single-profile formats return TaxonomyProfile directly.
    """

    profiles: tuple[IdentifiedProfile, ...]
