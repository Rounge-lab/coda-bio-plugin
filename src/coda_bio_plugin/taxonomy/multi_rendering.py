"""Dimension-ordered taxonomy loading with explicit artifact availability."""

from dataclasses import dataclass

from workflow_coda.context import RenderContext
from workflow_coda.errors import ArtifactUnavailableError

from ..community.hierarchy import HierarchyAbundance
from ..shared.multi_parameters import MultiRenderSpec, SampleAddress
from ..shared.rendering import RenderSpec
from .rendering import paragraph, read_report


@dataclass(frozen=True, slots=True)
class SampleReport:
    """One selected composition, including unavailable and empty inputs."""

    address: SampleAddress
    report: HierarchyAbundance | None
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


def unavailable_message(
    component_id: str,
    samples: tuple[SampleReport, ...],
) -> str:
    """Explain an entirely unavailable selection."""
    details = "; ".join(
        f"{sample.address.binding.value!r}: {sample.unavailable}"
        for sample in samples
        if sample.unavailable is not None
    )
    message = f"{component_id}: no selected taxonomy artifacts are available."
    return f"{message} {details}" if details else message


def availability_html(samples: tuple[SampleReport, ...]) -> str:
    """Keep omitted artifacts visible without manufacturing data rows."""
    included = sum(sample.report is not None for sample in samples)
    body = paragraph(f"Included {included} of {len(samples)} selected profiles.")
    for sample in samples:
        if sample.report is None:
            body += paragraph(
                f"{sample.address.binding.value}: "
                f"{sample.unavailable or 'Artifact unavailable'}"
            )
    return body
