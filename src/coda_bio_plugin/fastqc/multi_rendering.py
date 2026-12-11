"""Multi-FastQC cohort loading and explicit module availability."""

from dataclasses import dataclass

from workflow_coda.context import RenderContext
from workflow_coda.errors import ArtifactUnavailableError

from .multi_parameters import MultiRenderSpec, SampleAddress
from .parser import FastqcModule, FastqcReport
from .rendering import RenderSpec, read_report


@dataclass(frozen=True, slots=True)
class SampleReport:
    """One selected sample, preserving artifact availability separately."""

    address: SampleAddress
    report: FastqcReport | None
    unavailable: str | None


@dataclass(frozen=True, slots=True)
class SampleModule:
    """One sample's requested module, including valid empty results."""

    sample: SampleReport
    module: FastqcModule | None
    unavailable: str | None


def read_cohort(
    context: RenderContext,
    component_id: str,
    spec: MultiRenderSpec,
) -> tuple[SampleReport, ...]:
    """Read selected artifacts in axis order; convert only unavailability."""
    samples: list[SampleReport] = []
    for address in spec.samples:
        single_spec = RenderSpec(
            artifact_type=address.artifact_type,
            caption=None,
            include_table=False,
        )
        try:
            report = read_report(context, component_id, single_spec)
        except ArtifactUnavailableError as exc:
            samples.append(
                SampleReport(
                    address=address,
                    report=None,
                    unavailable=str(exc),
                )
            )
        else:
            samples.append(
                SampleReport(
                    address=address,
                    report=report,
                    unavailable=None,
                )
            )
    return tuple(samples)


def select_modules(
    component_id: str,
    cohort: tuple[SampleReport, ...],
    module_name: str,
) -> tuple[SampleModule, ...]:
    """Retain every selected sample and distinguish missing from empty."""
    selected: list[SampleModule] = []
    for sample in cohort:
        if sample.report is None:
            selected.append(
                SampleModule(
                    sample=sample,
                    module=None,
                    unavailable=sample.unavailable,
                )
            )
            continue

        module = sample.report.find_module(module_name)
        unavailable = None
        if module is None:
            unavailable = (
                f"{component_id}: artifact {sample.address.artifact_type!r} "
                f"carries no module {module_name!r}"
            )
        selected.append(
            SampleModule(
                sample=sample,
                module=module,
                unavailable=unavailable,
            )
        )
    return tuple(selected)
