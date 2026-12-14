"""Shared multi-artifact parameters, recorded axes, and concrete addresses."""

import re
from collections import Counter
from dataclasses import dataclass
from typing import Final

from pydantic import TypeAdapter, ValidationError
from workflow_coda.components import ComponentParameters
from workflow_coda.context import RenderContext
from workflow_coda.core.table import _copy_rows_from, _max_visible_rows_from
from workflow_coda.errors import ArtifactUnavailableError
from workflow_coda.manifest.dimensions import (
    DimensionAxis,
    DimensionName,
    DimensionValue,
)
from workflow_coda.manifest.types import ArtifactType

from .rendering import parse_parameters

_DIMENSION_ADAPTER: Final = TypeAdapter(DimensionName)
_AXIS_ADAPTER: Final = TypeAdapter(DimensionAxis)
_ARTIFACT_ADAPTER: Final = TypeAdapter(ArtifactType)


@dataclass(frozen=True, slots=True)
class SampleAddress:
    """One selected binding and its validated concrete artifact type."""

    binding: DimensionValue
    artifact_type: str


@dataclass(frozen=True, slots=True)
class MultiRenderSpec:
    """Fully validated multi-component configuration."""

    dimension: str
    samples: tuple[SampleAddress, ...]
    caption: str | None
    include_table: bool
    max_visible_rows: int | None
    copy_rows: str


def _dimension(
    component_id: str,
    parameters: ComponentParameters,
) -> str:
    try:
        return _DIMENSION_ADAPTER.validate_python(parameters.get("dimension"))
    except ValidationError as exc:
        raise ValueError(
            f"{component_id}: parameter 'dimension' must be a lowercase "
            f"dimension name such as 'sample': {exc}"
        ) from exc


def _explicit_axis(
    component_id: str,
    value: object,
) -> tuple[DimensionValue, ...]:
    if not isinstance(value, list):
        raise ValueError(
            f"{component_id}: parameter 'axis' must be a non-empty list "
            f"of value/token mappings, got {value!r}"
        )
    try:
        return _AXIS_ADAPTER.validate_python(value)
    except ValidationError as exc:
        raise ValueError(f"{component_id}: invalid parameter 'axis': {exc}") from exc


def _check_catalog_pairs(
    component_id: str,
    dimension: str,
    axis: tuple[DimensionValue, ...],
    catalog_axis: tuple[DimensionValue, ...],
) -> None:
    recorded = {binding.value: binding.token for binding in catalog_axis}
    for binding in axis:
        if binding.value not in recorded:
            raise ValueError(
                f"{component_id}: axis value {binding.value!r} is not recorded "
                f"in manifest dimension {dimension!r}"
            )
        expected = recorded[binding.value]
        if binding.token != expected:
            raise ValueError(
                f"{component_id}: axis value {binding.value!r} in dimension "
                f"{dimension!r} must retain recorded token {expected!r}, "
                f"got {binding.token!r}"
            )


def _resolve_axis(
    context: RenderContext,
    component_id: str,
    parameters: ComponentParameters,
    dimension: str,
) -> tuple[DimensionValue, ...]:
    catalog_axis = context.store.manifest.dimensions.get(dimension)
    explicit = parameters.get("axis")

    if explicit is None:
        if catalog_axis is None:
            raise ArtifactUnavailableError(
                f"{component_id}: manifest declares no dimension {dimension!r}; "
                "no recorded bindings are available for this comparison"
            )
        return catalog_axis

    axis = _explicit_axis(component_id, explicit)
    if catalog_axis is not None:
        _check_catalog_pairs(component_id, dimension, axis, catalog_axis)
    return axis


def _template_pattern(
    component_id: str,
    template: str,
    dimension: str,
) -> re.Pattern[str]:
    pattern = re.compile(r"\{" + re.escape(dimension) + r"(?:\.(token|value))?\}")
    matches = tuple(pattern.finditer(template))
    if not matches:
        raise ValueError(
            f"{component_id}: parameter 'artifact' must contain "
            f"{{{dimension}}}, {{{dimension}.token}}, or "
            f"{{{dimension}.value}}"
        )

    # Remove recognized placeholders to inspect author-owned syntax.
    # Replacement fragments are deliberately not inspected or reparsed here.
    remainder = pattern.sub("", template)
    if "{" in remainder or "}" in remainder:
        raise ValueError(
            f"{component_id}: artifact template {template!r} contains "
            f"unsupported or unresolved brace syntax; only dimension "
            f"{dimension!r} may remain for this component to expand"
        )
    return pattern


def _address(
    component_id: str,
    template: str,
    pattern: re.Pattern[str],
    binding: DimensionValue,
) -> SampleAddress:
    def replacement(match: re.Match[str]) -> str:
        return binding.value if match.group(1) == "value" else binding.token

    expanded = pattern.sub(replacement, template)
    try:
        artifact_type = _ARTIFACT_ADAPTER.validate_python(expanded)
    except ValidationError as exc:
        raise ValueError(
            f"{component_id}: artifact template {template!r} produces invalid "
            f"artifact type {expanded!r} for axis value {binding.value!r}: {exc}"
        ) from exc
    return SampleAddress(binding=binding, artifact_type=artifact_type)


def parse_multi_parameters(
    context: RenderContext,
    component_id: str,
    parameters: ComponentParameters,
    *,
    supports_table: bool,
    extra_parameters: frozenset[str] = frozenset(),
) -> MultiRenderSpec:
    """Validate configuration before resolving bindings and reading artifacts."""
    common = parse_parameters(
        component_id,
        parameters,
        supports_table=supports_table,
        extra_parameters=(
            frozenset({"dimension", "axis", "max_visible_rows", "copy_rows"})
            | extra_parameters
        ),
    )
    try:
        max_visible_rows = _max_visible_rows_from(parameters)
        copy_rows = _copy_rows_from(parameters)
    except ValueError as exc:
        message = str(exc).removeprefix("core.table: ")
        raise ValueError(f"{component_id}: {message}") from exc

    dimension = _dimension(component_id, parameters)
    pattern = _template_pattern(
        component_id,
        common.artifact_type,
        dimension,
    )
    axis = _resolve_axis(context, component_id, parameters, dimension)
    samples = tuple(
        _address(component_id, common.artifact_type, pattern, binding)
        for binding in axis
    )

    counts = Counter(sample.artifact_type for sample in samples)
    duplicates = [artifact_type for artifact_type, count in counts.items() if count > 1]
    if duplicates:
        raise ValueError(
            f"{component_id}: axis expansion produces duplicate artifact "
            f"addresses: {', '.join(repr(item) for item in duplicates)}"
        )

    return MultiRenderSpec(
        dimension=dimension,
        samples=samples,
        caption=common.caption,
        include_table=common.include_table,
        max_visible_rows=max_visible_rows,
        copy_rows=copy_rows,
    )
