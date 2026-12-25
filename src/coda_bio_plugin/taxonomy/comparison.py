"""Cross-profile taxonomy alignment and per-rank display selection.

Local node IDs never establish cross-profile identity. Values retain
their supplied units; missing and absent categories are not converted
to zero.
"""

import math
from dataclasses import dataclass

from ..community.model import TaxonomyNode
from ..community.rank import RankCategory, aggregate_rank
from .multi_rendering import SampleReport

type CategoryKey = tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ComparisonCategory:
    """One aligned display category across included profiles."""

    key: CategoryKey
    kind: str
    label: str
    values: tuple[float | None, ...]
    known_values: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class RankComparison:
    """Precomputed display categories for one declared rank."""

    rank: str
    label: str
    categories: tuple[ComparisonCategory, ...]


@dataclass(frozen=True, slots=True)
class TaxonomyComparison:
    """One dataset shared by every embedded rank view."""

    samples: tuple[SampleReport, ...]
    units: str
    denominator: str
    ranks: tuple[RankComparison, ...]
    identity_policy: str


def _sum(values: list[float]) -> float:
    try:
        result = math.fsum(values)
    except OverflowError as exc:
        raise ValueError("Taxonomy comparison: abundance sum overflows") from exc
    if not math.isfinite(result):
        raise ValueError("Taxonomy comparison: abundance sum is not finite")
    return result


def _shared_namespace(
    samples: tuple[SampleReport, ...],
) -> str | None:
    """Use external identity only when all taxon nodes support it."""
    namespaces: set[str] = set()
    found_taxon = False
    for sample in samples:
        assert sample.report is not None
        for node in sample.report.profile.nodes:
            if node.kind != "taxon":
                continue
            found_taxon = True
            if node.taxon_id is None or node.taxonomy_namespace is None:
                return None
            namespaces.add(node.taxonomy_namespace)

    if not found_taxon or len(namespaces) != 1:
        return None
    return next(iter(namespaces))


def _category_key(
    category: RankCategory,
    nodes: dict[str, TaxonomyNode],
    namespace: str | None,
) -> CategoryKey:
    if category.kind == "unknown":
        return ("unknown",)

    anchor = nodes[category.anchor_id]
    if namespace is not None:
        assert anchor.taxon_id is not None
        assert anchor.taxonomy_namespace == namespace
        return (
            category.kind,
            "external",
            namespace,
            anchor.rank or "",
            anchor.taxon_id,
        )

    # Fixed-width lineage entries retain rank and node kind, not just name.
    lineage = tuple(
        part
        for node_id in category.lineage
        for node in (nodes[node_id],)
        for part in (node.kind, node.rank or "", node.label)
    )
    return (category.kind, "lineage", *lineage)


def _aligned_rank(
    samples: tuple[SampleReport, ...],
    *,
    rank: str,
    rank_label: str,
    namespace: str | None,
    top_n: int,
) -> RankComparison:
    per_sample: list[dict[CategoryKey, RankCategory]] = []
    labels: dict[CategoryKey, str] = {}
    kinds: dict[CategoryKey, str] = {}

    for sample in samples:
        assert sample.report is not None
        nodes = {node.node_id: node for node in sample.report.profile.nodes}
        aggregate = aggregate_rank(sample.report, rank=rank)
        categories: dict[CategoryKey, RankCategory] = {}

        for category in aggregate.categories:
            key = _category_key(category, nodes, namespace)
            if key in categories:
                raise ValueError(
                    "Taxonomy comparison: profile "
                    f"{sample.address.binding.value!r} contains "
                    f"ambiguous identities at rank {rank!r}"
                )
            previous_label = labels.get(key)
            if previous_label is not None and previous_label != category.label:
                raise ValueError(
                    "Taxonomy comparison: the same external category "
                    f"has conflicting labels at rank {rank!r}: "
                    f"{previous_label!r} and {category.label!r}"
                )
            categories[key] = category
            labels.setdefault(key, category.label)
            kinds.setdefault(key, category.kind)

        per_sample.append(categories)

    aligned = tuple(
        ComparisonCategory(
            key=key,
            kind=kinds[key],
            label=labels[key],
            values=tuple(
                categories[key].value if key in categories else None
                for categories in per_sample
            ),
            known_values=tuple(
                categories[key].known_value if key in categories else 0.0
                for categories in per_sample
            ),
        )
        for key in labels
    )

    assigned = sorted(
        (category for category in aligned if category.kind == "assigned"),
        key=lambda category: (
            -_sum(list(category.known_values)),
            category.key,
        ),
    )
    selected = assigned[:top_n]
    remainder = assigned[top_n:]
    retained = [
        *selected,
        *(category for category in aligned if category.kind != "assigned"),
    ]

    if remainder:
        other_values: list[float | None] = []
        other_known: list[float] = []
        for index in range(len(samples)):
            values = [category.values[index] for category in remainder]
            other_values.append(
                None
                if any(value is None for value in values)
                else _sum([value for value in values if value is not None])
            )
            other_known.append(
                _sum([category.known_values[index] for category in remainder])
            )
        retained.append(
            ComparisonCategory(
                key=("other-assigned",),
                kind="other",
                label="Other assigned taxa",
                values=tuple(other_values),
                known_values=tuple(other_known),
            )
        )

    return RankComparison(
        rank=rank,
        label=rank_label,
        categories=tuple(retained),
    )


def build_comparison(
    supplied: tuple[SampleReport, ...],
    *,
    top_n: int,
) -> TaxonomyComparison:
    """Validate compatibility and precompute every declared rank."""
    if isinstance(top_n, bool) or not isinstance(top_n, int) or top_n <= 0:
        raise ValueError("Taxonomy comparison: top_n must be a positive integer")

    samples = tuple(sample for sample in supplied if sample.report is not None)
    if len(samples) < 2:
        raise ValueError("Taxonomy comparison requires at least two available profiles")

    first = samples[0].report
    assert first is not None
    profile = first.profile
    rank_keys = tuple(rank.key for rank in profile.ranks)

    if profile.denominator == "unknown":
        raise ValueError("Taxonomy comparison requires an explicit denominator")

    for sample in samples[1:]:
        assert sample.report is not None
        other = sample.report.profile
        if other.units != profile.units:
            raise ValueError(
                "Taxonomy comparison: selected profiles have "
                "incompatible abundance units"
            )
        if other.denominator != profile.denominator:
            raise ValueError(
                "Taxonomy comparison: selected profiles have "
                "incompatible abundance denominators"
            )
        if tuple(rank.key for rank in other.ranks) != rank_keys:
            raise ValueError(
                "Taxonomy comparison: selected profiles must declare "
                "the same ordered rank keys"
            )

    namespace = _shared_namespace(samples)
    return TaxonomyComparison(
        samples=samples,
        units=profile.units,
        denominator=profile.denominator,
        ranks=tuple(
            _aligned_rank(
                samples,
                rank=rank.key,
                rank_label=rank.label,
                namespace=namespace,
                top_n=top_n,
            )
            for rank in profile.ranks
        ),
        identity_policy=(
            f"External taxonomic identity in namespace {namespace!r}"
            if namespace is not None
            else "Exact full supplied lineage identity"
        ),
    )
