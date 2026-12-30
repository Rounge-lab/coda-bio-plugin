"""Dimension-selected annotation artifacts with source provenance."""

from dataclasses import dataclass, replace

from workflow_coda.components import ComponentParameters
from workflow_coda.context import RenderContext
from workflow_coda.errors import ArtifactUnavailableError

from ..shared.multi_parameters import (
    MultiRenderSpec,
    SampleAddress,
    parse_multi_parameters,
)
from ..shared.rendering import RenderSpec
from .model import AnnotatedRecord, AnnotationCollection
from .parameters import AnnotationSpec, AnnotationView, parse_annotation_parameters
from .rendering import read_collection
from .tables import TableProvenance


@dataclass(frozen=True, slots=True)
class SampleAnnotations:
    """One selected binding and its available source collection."""

    address: SampleAddress
    collection: AnnotationCollection | None
    unavailable: str | None


def parse_cohort_parameters(
    context: RenderContext,
    component_id: str,
    parameters: ComponentParameters,
    *,
    view: AnnotationView,
) -> tuple[AnnotationSpec, MultiRenderSpec]:
    """Validate component shape before resolving the dimension axis."""
    spec = parse_annotation_parameters(
        component_id,
        parameters,
        view=view,
        multi=True,
    )

    # Component-specific parameters and table policies were validated above.
    # Pass only common address options to the shared dimension resolver.
    address_parameters = {
        key: value
        for key, value in parameters.items()
        if key in {"artifact", "caption", "dimension", "axis"}
    }
    multi = parse_multi_parameters(
        context,
        component_id,
        address_parameters,
        supports_table=False,
    )
    return spec, multi


def read_cohort(
    context: RenderContext,
    component_id: str,
    spec: AnnotationSpec,
    multi: MultiRenderSpec,
) -> tuple[SampleAnnotations, ...]:
    """Read available artifacts without suppressing format or parsing errors."""
    samples: list[SampleAnnotations] = []
    for address in multi.samples:
        single = replace(
            spec,
            common=RenderSpec(
                artifact_type=address.artifact_type,
                caption=None,
                include_table=False,
            ),
        )
        try:
            collection = read_collection(context, component_id, single)
        except ArtifactUnavailableError as exc:
            samples.append(SampleAnnotations(address, None, str(exc)))
        else:
            samples.append(SampleAnnotations(address, collection, None))
    return tuple(samples)


def pooled_collection(
    samples: tuple[SampleAnnotations, ...],
    dimension: str,
) -> tuple[AnnotationCollection, TableProvenance]:
    """Concatenate retained objects without changing source-local indexes."""
    records = tuple(
        record
        for sample in samples
        if sample.collection is not None
        for record in sample.collection.records
    )
    diagnostics = tuple(
        diagnostic
        for sample in samples
        if sample.collection is not None
        for diagnostic in sample.collection.diagnostics
    )
    provenance = TableProvenance(
        dimension=dimension,
        records={
            id(record): sample.address.binding.value
            for sample in samples
            if sample.collection is not None
            for record in sample.collection.records
        },
        diagnostics={
            id(diagnostic): sample.address.binding.value
            for sample in samples
            if sample.collection is not None
            for diagnostic in sample.collection.diagnostics
        },
    )
    return AnnotationCollection(records, diagnostics), provenance


def selected_records(
    samples: tuple[SampleAnnotations, ...],
    record_id: str | None,
    *,
    component_id: str,
) -> tuple[tuple[AnnotatedRecord, ...], tuple[str, ...]]:
    """Match an exact ID across artifacts, allowing cross-artifact repetition."""
    records: list[AnnotatedRecord] = []
    unmatched: list[str] = []

    for sample in samples:
        if sample.collection is None:
            continue
        matches = tuple(
            record
            for record in sample.collection.records
            if record_id is None or record.id == record_id
        )
        records.extend(matches)
        if record_id is not None and not matches:
            unmatched.append(sample.address.binding.value)

    if record_id is not None and not records:
        available = "; ".join(
            f"{sample.address.binding.value!r}: "
            + ", ".join(repr(record.id) for record in sample.collection.records)
            for sample in samples
            if sample.collection is not None
        )
        raise ValueError(
            f"{component_id}: record_id {record_id!r} matches no available "
            f"record; available record IDs: {available}"
        )
    return tuple(records), tuple(unmatched)


def unavailable_message(
    component_id: str,
    samples: tuple[SampleAnnotations, ...],
) -> str:
    details = "; ".join(
        f"{sample.address.binding.value!r}: {sample.unavailable}"
        for sample in samples
        if sample.unavailable is not None
    )
    return f"{component_id}: no selected GenBank artifacts are available. {details}"
