"""Taxonomy component rendering and declarations."""

from dataclasses import replace
from typing import Final

from workflow_coda.components import (
    ComponentChrome,
    ComponentParameters,
    PlacementInfo,
    RenderedComponent,
    ReportComponent,
)
from workflow_coda.context import RenderContext
from workflow_coda.errors import ArtifactUnavailableError

from ..shared.assets import core_table_assets, guard_core_table_js
from ..shared.multi_parameters import parse_multi_parameters
from ..shared.rendering import (
    parse_parameters,
    parse_table_policy,
)
from .figures import build_sunburst, sunburst_unavailable_message
from .multi_rendering import (
    availability_html,
    read_cohort,
    unavailable_message,
)
from .rendering import (
    caption_html,
    paragraph,
    profile_scope_html,
    read_report,
    reconciliation_html,
)
from .tables import complete_table_html

_CORE_TABLE_CSS, _CORE_TABLE_JS = core_table_assets()
TAXONOMY_TABLE_JS: Final[str] = guard_core_table_js(_CORE_TABLE_JS)

_TABLE_PARAMETERS: Final[frozenset[str]] = frozenset(
    {"max_visible_rows", "copy_rows", "round_digits"}
)

_TABLE_EXPLANATION: Final[str] = (
    "Every supplied node is retained. Nodes with both direct and clade "
    "observations have separate observation rows. Reported direct and "
    "clade values are constraints and must not be added together. "
    "Reconciled values repeat on those rows and must not be summed "
    "across the table. No observation is distinct from an explicitly "
    "unavailable observation and from a reported zero. "
    "The established clade lower bound is not a complete abundance "
    "when the reconciled clade abundance is unavailable. "
    "Residual abundance is mass not resolved into supplied children; "
    "it does not necessarily mean biological unclassification. "
    "Abundances remain in their supplied units and are not rescaled."
)


def _wrap(body: str, caption: str | None) -> str:
    """Wrap plugin-owned content without additional assets."""
    return f"<div>{body}{caption_html(caption)}</div>"


def render_table(
    context: RenderContext,
    _info: PlacementInfo,
    parameters: ComponentParameters,
) -> RenderedComponent:
    """Render one profile or dimension-selected profiles identically."""
    component_id = "bio.taxonomy_table"
    multi = "dimension" in parameters

    # Validate all accepted keys and table policies before artifact access.
    common = parse_parameters(
        component_id,
        parameters,
        supports_table=False,
        extra_parameters=(
            _TABLE_PARAMETERS | {"dimension", "axis"} if multi else _TABLE_PARAMETERS
        ),
    )
    policy = parse_table_policy(component_id, parameters)

    if multi:
        address_parameters = {
            key: value
            for key, value in parameters.items()
            if key in {"artifact", "caption", "dimension", "axis"}
        }
        try:
            spec = parse_multi_parameters(
                context,
                component_id,
                address_parameters,
                supports_table=False,
            )
            samples = read_cohort(context, component_id, spec)
        except ArtifactUnavailableError as exc:
            return RenderedComponent.unavailable(str(exc))

        if not any(sample.report is not None for sample in samples):
            return RenderedComponent.unavailable(
                unavailable_message(component_id, samples)
            )

        reports = tuple(
            (sample.address.binding.value, sample.report)
            for sample in samples
            if sample.report is not None
        )
        body = availability_html(samples)
        body += complete_table_html(
            context,
            reports,
            policy,
            dimension=spec.dimension,
        )
        for sample in samples:
            if sample.report is None:
                continue
            if not sample.report.profile.observations:
                body += paragraph(
                    f"{sample.address.binding.value}: "
                    "this profile contains no abundance observations."
                )
            if sample.report.notes:
                body += paragraph(f"Reconciliation for {sample.address.binding.value}:")
                body += reconciliation_html(sample.report)
    else:
        if "{" in common.artifact_type or "}" in common.artifact_type:
            raise ValueError(
                f"{component_id}: artifact placeholders require dimension-based input"
            )
        try:
            report = read_report(context, component_id, common)
        except ArtifactUnavailableError as exc:
            return RenderedComponent.unavailable(str(exc))

        body = complete_table_html(
            context,
            ((None, report),),
            policy,
        )
        if not report.profile.observations:
            body += paragraph("This profile contains no abundance observations.")
        body += reconciliation_html(report)

    body += paragraph(_TABLE_EXPLANATION)
    return RenderedComponent.from_html(_wrap(body, common.caption))


_SUNBURST_EXPLANATION: Final[str] = (
    "Sector areas are computed from non-overlapping direct abundance "
    "and descendant contributions, without rescaling. Reported clade "
    "observations are separate constraints, not additional plotted mass. "
    "Residual direct abundance represents mass not resolved into supplied "
    "children; it does not necessarily mean biological unclassification. "
    "Feature and source-record terminals are retained where supplied. "
    "Colors identify assigned taxa, not abundance or biological quality; "
    "the categorical palette cycles, and unknown taxonomy uses muted color. "
    "Click a sector to explore its descendants and use Plotly's native "
    "ancestor navigation to move back."
)


def render_sunburst(
    context: RenderContext,
    _info: PlacementInfo,
    parameters: ComponentParameters,
) -> RenderedComponent:
    """Render one complete profile using native Plotly navigation."""
    component_id = "bio.taxonomy_sunburst"
    spec = parse_parameters(
        component_id,
        parameters,
        supports_table=False,
    )
    if "{" in spec.artifact_type or "}" in spec.artifact_type:
        raise ValueError(
            f"{component_id}: artifact placeholders are not supported; "
            "this component requires one explicit profile artifact"
        )

    try:
        report = read_report(context, component_id, spec)
    except ArtifactUnavailableError as exc:
        return RenderedComponent.unavailable(str(exc))

    prefix = profile_scope_html(report)
    suffix = paragraph(_SUNBURST_EXPLANATION) + reconciliation_html(report)

    if not report.profile.observations:
        return RenderedComponent.from_html(
            _wrap(
                prefix
                + paragraph("This profile contains no abundance observations.")
                + suffix,
                spec.caption,
            )
        )

    unavailable = sunburst_unavailable_message(component_id, report)
    if unavailable is not None:
        return RenderedComponent.unavailable(unavailable)

    if not any(
        abundance.direct is not None and abundance.direct > 0
        for abundance in report.nodes
    ):
        return RenderedComponent.from_html(
            _wrap(
                prefix
                + paragraph("This profile has no positive direct abundance to display.")
                + suffix,
                spec.caption,
            )
        )

    figure, description, binding = build_sunburst(context.theme, report)
    result = RenderedComponent.from_figure(
        figure,
        description=description,
        theme=binding,
    )
    assert result.html is not None
    return replace(
        result,
        html=_wrap(prefix + result.html + suffix, spec.caption),
    )


TAXONOMY_COMPONENTS: Final[tuple[ReportComponent, ...]] = (
    ReportComponent(
        id="bio.taxonomy_table",
        title="Complete taxonomy table",
        description=(
            "Complete taxonomy nodes, reported observations, and reconciled abundance."
        ),
        render=render_table,
        chrome=ComponentChrome.CARD,
        css=_CORE_TABLE_CSS,
        js=TAXONOMY_TABLE_JS,
    ),
    ReportComponent(
        id="bio.taxonomy_sunburst",
        title="Taxonomy sunburst",
        description="One supplied taxonomy composition and its hierarchy.",
        render=render_sunburst,
        chrome=ComponentChrome.CARD,
    ),
)
