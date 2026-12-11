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
    """Validated artifact selection, table policies, and read section."""

    selection: MultiRenderSpec
    section: str | None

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


def parse_multi_parameters(
    context: RenderContext,
    component_id: str,
    parameters: ComponentParameters,
    *,
    supports_table: bool,
    requires_section: bool = False,
) -> FastpMultiRenderSpec:
    """Validate selection and tool-specific parameters before artifact reads."""
    section: str | None = None
    if requires_section:
        value = parameters.get("section")
        if not isinstance(value, str) or value not in READ_SECTIONS:
            available = ", ".join(repr(name) for name in READ_SECTIONS)
            raise ValueError(
                f"{component_id}: parameter 'section' must name one of "
                f"{available}; got {value!r}"
            )
        section = value

    selection = parse_common_multi_parameters(
        context,
        component_id,
        parameters,
        supports_table=supports_table,
        extra_parameters=(frozenset({"section"}) if requires_section else frozenset()),
    )
    return FastpMultiRenderSpec(selection=selection, section=section)
