"""Deterministic categorical groups independent of plot geometry."""

import json
from dataclasses import dataclass

from .model import AnnotatedFeature


@dataclass(frozen=True, slots=True)
class FeatureGroup:
    """One categorical identity and its presentation label."""

    key: tuple[str, ...]
    label: str
    missing: bool = False


def strand_label(feature: AnnotatedFeature) -> str:
    """Describe strand without inferring direction from unknown parts."""
    location = feature.source.location
    if location is None:
        return "Unknown"
    strands = {part.strand for part in location.parts}
    if strands == {1}:
        return "Forward"
    if strands == {-1}:
        return "Reverse"
    if len(strands) > 1:
        return "Mixed"
    return "Unknown"


def feature_group(
    feature: AnnotatedFeature,
    group_by: str,
) -> FeatureGroup:
    """Resolve a validated grouping policy."""
    if group_by == "none":
        return FeatureGroup(("none",), "Features")
    if group_by == "type":
        return FeatureGroup(("type", feature.type), feature.type)
    if group_by == "strand":
        label = strand_label(feature)
        return FeatureGroup(("strand", label), label)

    if not group_by.startswith("qualifier:"):
        raise ValueError(f"Unsupported annotation grouping {group_by!r}")

    key = group_by.removeprefix("qualifier:")
    values = feature.qualifier_values(key)
    if not values:
        return FeatureGroup(("missing", key), "Not supplied", missing=True)
    # JSON notation makes multivalue labels unambiguous and retains empties.
    label = values[0] if len(values) == 1 and values[0] else json.dumps(values)
    return FeatureGroup(("qualifier", key, *values), label)


def ordered_groups(
    features: tuple[AnnotatedFeature, ...],
    group_by: str,
) -> tuple[FeatureGroup, ...]:
    """Assign categories in source order before geometry construction."""
    result: dict[tuple[str, ...], FeatureGroup] = {}
    for feature in features:
        group = feature_group(feature, group_by)
        result.setdefault(group.key, group)
    return tuple(result.values())
