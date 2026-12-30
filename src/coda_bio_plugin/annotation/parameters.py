"""Validated annotation component configuration and record selection."""

from dataclasses import dataclass
from typing import Literal

from workflow_coda.components import ComponentParameters
from workflow_coda.text import has_visible_text

from ..shared.rendering import (
    RenderSpec,
    TablePolicy,
    parse_parameters,
    parse_table_policy,
)
from .model import AnnotatedRecord, AnnotationCollection

type AnnotationView = Literal["overview", "table", "plot"]
type AnnotationLayout = Literal["linear", "circular"]


@dataclass(frozen=True, slots=True)
class AnnotationSpec:
    """Common input and view-specific annotation parameters."""

    common: RenderSpec
    policy: TablePolicy
    record_id: str | None = None
    feature_types: tuple[str, ...] = ("CDS", "tRNA", "rRNA")
    group_by: str = "type"
    tick_step: int | None = None
    layout: AnnotationLayout = "linear"


def _tick_step(
    component_id: str,
    parameters: ComponentParameters,
) -> int | None:
    if "tick_step" not in parameters:
        return None
    value = parameters["tick_step"]
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(
            f"{component_id}: parameter 'tick_step' must be a "
            f"strictly positive integer in bp, got {value!r}"
        )
    return value


def _record_id(
    component_id: str,
    parameters: ComponentParameters,
) -> str | None:
    if "record_id" not in parameters:
        return None
    value = parameters["record_id"]
    if not isinstance(value, str) or not has_visible_text(value):
        raise ValueError(
            f"{component_id}: parameter 'record_id' must contain visible "
            f"text, got {value!r}"
        )
    return value


def _feature_types(
    component_id: str,
    parameters: ComponentParameters,
) -> tuple[str, ...]:
    value = parameters.get("feature_types", ["CDS", "tRNA", "rRNA"])
    if not isinstance(value, list) or any(
        not isinstance(item, str) or not has_visible_text(item) for item in value
    ):
        raise ValueError(
            f"{component_id}: parameter 'feature_types' must be a list "
            f"of nonempty strings, got {value!r}"
        )
    result = tuple(str(item) for item in value)
    if len(set(result)) != len(result):
        raise ValueError(
            f"{component_id}: parameter 'feature_types' contains duplicates"
        )
    return result


def _group_by(
    component_id: str,
    parameters: ComponentParameters,
) -> str:
    value = parameters.get("group_by", "type")
    if isinstance(value, str):
        if value in ("none", "type", "strand"):
            return value
        if value.startswith("qualifier:") and has_visible_text(
            value.removeprefix("qualifier:")
        ):
            return value
    raise ValueError(
        f"{component_id}: parameter 'group_by' must be 'none', 'type', "
        f"'strand', or 'qualifier:KEY', got {value!r}"
    )


def parse_annotation_parameters(
    component_id: str,
    parameters: ComponentParameters,
    *,
    view: AnnotationView,
    multi: bool = False,
) -> AnnotationSpec:
    """Validate configuration before artifact access."""
    extra = (
        frozenset({"record_id", "layout", "feature_types", "group_by", "tick_step"})
        if view == "plot"
        else frozenset({"max_visible_rows", "copy_rows"})
    )
    if view == "table":
        extra |= {"record_id"}

    if multi:
        if view == "plot":
            raise ValueError(f"{component_id}: genome plots do not support dimensions")
        extra |= {"dimension", "axis"}

    common = parse_parameters(
        component_id,
        parameters,
        supports_table=False,
        extra_parameters=extra,
    )
    if not multi and ("{" in common.artifact_type or "}" in common.artifact_type):
        raise ValueError(
            f"{component_id}: artifact must be a concrete address "
            "unless dimension is supplied"
        )

    if view != "plot":
        return AnnotationSpec(
            common=common,
            policy=parse_table_policy(component_id, parameters),
            record_id=(
                _record_id(component_id, parameters) if view == "table" else None
            ),
        )

    layout = parameters.get("layout", "linear")
    if layout not in ("linear", "circular"):
        raise ValueError(
            f"{component_id}: parameter 'layout' must be "
            f"'linear' or 'circular', got {layout!r}"
        )
    return AnnotationSpec(
        common=common,
        policy=TablePolicy(),
        record_id=_record_id(component_id, parameters),
        feature_types=_feature_types(component_id, parameters),
        group_by=_group_by(component_id, parameters),
        tick_step=_tick_step(component_id, parameters),
        layout="circular" if layout == "circular" else "linear",
    )


def select_records(
    collection: AnnotationCollection,
    record_id: str | None,
    *,
    component_id: str,
    require_single: bool,
) -> tuple[AnnotatedRecord, ...]:
    """Select exact IDs without silently choosing among multiple records."""
    if record_id is not None:
        matches = tuple(
            record for record in collection.records if record.id == record_id
        )
        if len(matches) == 1:
            return matches
    elif not require_single or len(collection.records) == 1:
        return collection.records

    available = ", ".join(repr(record.id) for record in collection.records)
    if record_id is None:
        reason = "multiple records require an explicit 'record_id'"
    else:
        reason = f"record_id {record_id!r} does not select exactly one record"
    raise ValueError(f"{component_id}: {reason}; available record IDs: {available}")
