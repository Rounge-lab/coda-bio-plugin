"""Multi-fastp selection and explicit read-section parameters."""

from dataclasses import dataclass

from workflow_coda.components import ComponentParameters
from workflow_coda.context import RenderContext

from ..shared.multi_parameters import (
    MultiRenderSpec,
    SampleAddress,
)
from ..shared.multi_parameters import (
    parse_multi_parameters as parse_common_multi_parameters,
)
from .parser import READ_SECTIONS


@dataclass(frozen=True, slots=True)
class FastpMultiRenderSpec:
    """Validated artifact selection, table policies, and read selection."""

    selection: MultiRenderSpec
    section: str | None
    stage: str | None = None
    include_per_base: bool = False

    @property
    def samples(self) -> tuple[SampleAddress, ...]:
        return self.selection.samples

    @property
    def caption(self) -> str | None:
        return self.selection.caption

    @property
    def include_table(self) -> bool:
        return self.selection.include_table

    @property
    def max_visible_rows(self) -> int | None:
        return self.selection.max_visible_rows

    @property
    def copy_rows(self) -> str:
        return self.selection.copy_rows

    @property
    def round_digits(self) -> int | None:
        return self.selection.round_digits


def parse_multi_parameters(
    context: RenderContext,
    component_id: str,
    parameters: ComponentParameters,
    *,
    supports_table: bool,
    requires_section: bool = False,
    supports_per_base: bool = False,
) -> FastpMultiRenderSpec:
    """Validate selection and tool-specific parameters before artifact reads."""
    section: str | None = None
    stage: str | None = None
    include_per_base = False
    extra_parameters: set[str] = set()

    if requires_section:
        extra_parameters.update({"section", "stage"})
        section_value = parameters.get("section")
        stage_value = parameters.get("stage")

        if "section" in parameters and "stage" in parameters:
            raise ValueError(
                f"{component_id}: specify either 'section' or 'stage', not both"
            )

        if "section" in parameters:
            if not isinstance(section_value, str) or section_value not in READ_SECTIONS:
                available = ", ".join(repr(name) for name in READ_SECTIONS)
                raise ValueError(
                    f"{component_id}: parameter 'section' must name one of "
                    f"{available}; got {section_value!r}"
                )
            section = section_value
        else:
            # Paired-read selection is the default.
            stage_value = parameters.get("stage", "before_filtering")
            if not isinstance(stage_value, str) or stage_value not in (
                "before_filtering",
                "after_filtering",
            ):
                raise ValueError(
                    f"{component_id}: parameter 'stage' must be "
                    "'before_filtering' or 'after_filtering'; "
                    f"got {stage_value!r}"
                )
            stage = stage_value

    if supports_per_base:
        extra_parameters.add("include_per_base")
        value = parameters.get("include_per_base", False)
        if not isinstance(value, bool):
            raise ValueError(
                f"{component_id}: parameter 'include_per_base' must be "
                f"a boolean; got {value!r}"
            )
        include_per_base = value

    selection = parse_common_multi_parameters(
        context,
        component_id,
        parameters,
        supports_table=supports_table,
        extra_parameters=frozenset(extra_parameters),
    )
    return FastpMultiRenderSpec(
        selection=selection,
        section=section,
        stage=stage,
        include_per_base=include_per_base,
    )
