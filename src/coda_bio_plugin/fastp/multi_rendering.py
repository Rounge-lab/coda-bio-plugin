"""Multi-fastp cohort loading and explicit section availability."""

from collections.abc import Callable
from dataclasses import dataclass

from workflow_coda.context import RenderContext
from workflow_coda.errors import ArtifactUnavailableError

from ..shared.multi_parameters import SampleAddress
from .multi_parameters import FastpMultiRenderSpec
from .parser import FastpReport
from .rendering import RenderSpec, read_report


@dataclass(frozen=True, slots=True)
class SampleReport:
    """A selected sample, retaining artifact availability independently."""

    address: SampleAddress
    report: FastpReport | None
    unavailable: str | None


@dataclass(frozen=True, slots=True)
class SampleSection[T]:
    """A selected section; valid empty data remains a present section."""

    sample: SampleReport
    section: T | None
    unavailable: str | None


def read_cohort(
    context: RenderContext,
    component_id: str,
    spec: FastpMultiRenderSpec,
) -> tuple[SampleReport, ...]:
    """Read in axis order; convert only artifact unavailability."""
    samples: list[SampleReport] = []
    for address in spec.samples:
        single_spec = RenderSpec(
            artifact_type=address.artifact_type,
            caption=None,
            include_table=False,
            section=None,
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


def select_sections[T](
    component_id: str,
    cohort: tuple[SampleReport, ...],
    section_name: str,
    selector: Callable[[FastpReport], T | None],
) -> tuple[SampleSection[T], ...]:
    """Select a typed section without dropping unavailable samples."""
    selected: list[SampleSection[T]] = []
    for sample in cohort:
        if sample.report is None:
            selected.append(
                SampleSection(
                    sample=sample,
                    section=None,
                    unavailable=sample.unavailable,
                )
            )
            continue

        section = selector(sample.report)
        unavailable = (
            f"{component_id}: artifact {sample.address.artifact_type!r} "
            f"carries no section {section_name!r}"
            if section is None
            else None
        )
        selected.append(
            SampleSection(
                sample=sample,
                section=section,
                unavailable=unavailable,
            )
        )
    return tuple(selected)
