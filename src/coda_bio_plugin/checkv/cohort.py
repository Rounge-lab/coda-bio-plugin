"""CheckV cohort loading with source provenance and explicit availability."""

from dataclasses import dataclass, replace
from typing import Protocol

from workflow_coda.components import ComponentParameters
from workflow_coda.context import RenderContext
from workflow_coda.errors import ArtifactUnavailableError

from ..shared.multi_parameters import SampleAddress, parse_multi_parameters
from ..shared.rendering import RenderSpec
from .components import CheckvSpec, _read
from .parser import CheckvCell, CheckvReport, CheckvRow


class FigureData(Protocol):
    """The source-data interface used by CheckV figure builders."""

    @property
    def rows(self) -> tuple[CheckvRow, ...]: ...

    def cell(self, row: CheckvRow, column: str) -> CheckvCell: ...


@dataclass(frozen=True, slots=True)
class SampleReport:
    """One selected artifact, including missing and valid empty reports."""

    address: SampleAddress
    report: CheckvReport | None
    unavailable: str | None


@dataclass(frozen=True, slots=True)
class PooledData:
    """A presentation view retaining the owner of every original row."""

    rows: tuple[CheckvRow, ...]
    owners: dict[int, CheckvReport]
    labels: dict[int, str]

    def cell(self, row: CheckvRow, column: str) -> CheckvCell:
        return self.owners[id(row)].cell(row, column)


def read_cohort(
    context: RenderContext,
    component_id: str,
    parameters: ComponentParameters,
    spec: CheckvSpec,
) -> tuple[SampleReport, ...]:
    """Resolve bindings after component-specific shape validation.

    Length-chart table policies were already rejected by the caller.
    The shared address parser receives only address and common options.
    """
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

    samples = []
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
            report = _read(context, component_id, single)
        except ArtifactUnavailableError as exc:
            samples.append(SampleReport(address, None, str(exc)))
        else:
            samples.append(SampleReport(address, report, None))
    return tuple(samples)


def pooled_data(samples: tuple[SampleReport, ...]) -> PooledData:
    rows = []
    owners = {}
    labels = {}
    for sample in samples:
        if sample.report is None:
            continue
        for row in sample.report.rows:
            rows.append(row)
            owners[id(row)] = sample.report
            labels[id(row)] = sample.address.binding.value
    return PooledData(tuple(rows), owners, labels)


def unavailable_message(
    component_id: str,
    samples: tuple[SampleReport, ...],
) -> str:
    details = "; ".join(
        f"{sample.address.binding.value!r}: {sample.unavailable}"
        for sample in samples
        if sample.unavailable is not None
    )
    return f"{component_id}: no selected CheckV artifacts are available. {details}"
