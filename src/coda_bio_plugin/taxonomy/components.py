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

from ..shared.component_assets import BIO_CSS, BIO_TABLE_CSS, BIO_TABLE_JS
from ..shared.multi_parameters import parse_multi_parameters
from ..shared.rendering import (
    parse_parameters,
    parse_table_policy,
)
from .comparison import build_comparison
from .figures import build_sunburst, sunburst_unavailable_message
from .multi_figures import build_multi_abundance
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

_TABLE_PARAMETERS: Final[frozenset[str]] = frozenset(
    {"max_visible_rows", "copy_rows", "round_digits"}
)

_TABLE_EXPLANATION: Final[str] = (
    "Each node appears once. Clade abundance includes descendant mass; "
    "do not sum it across hierarchy levels or add it to direct abundance. "
    "Unavailable values are not zero. Numeric bars show magnitude, "
    "not biological quality, and are omitted for mixed-unit selections. "
    "Complete source observations and reconciliation details are retained "
    "in the disclosure. Values are not normalized."
)


def _wrap(body: str, caption: str | None) -> str:
    return f'<div class="coda-bio">{body}{caption_html(caption)}</div>'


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
    "Sector areas include direct abundance and descendant contributions, "
    "without rescaling. Residual mass is not necessarily biologically "
    "unclassified. Click sectors to explore the supplied hierarchy."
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
        extra_parameters=frozenset({"color_rank"}),
    )
    requested_color_rank = parameters.get("color_rank")
    if "color_rank" in parameters and (
        not isinstance(requested_color_rank, str) or not requested_color_rank.strip()
    ):
        raise ValueError(f"{component_id}: color_rank must be a non-empty rank key")
    if "{" in spec.artifact_type or "}" in spec.artifact_type:
        raise ValueError(
            f"{component_id}: artifact placeholders are not supported; "
            "this component requires one explicit profile artifact"
        )

    try:
        report = read_report(context, component_id, spec)
    except ArtifactUnavailableError as exc:
        return RenderedComponent.unavailable(str(exc))

    rank_keys = tuple(rank.key for rank in report.profile.ranks)
    color_rank = (
        requested_color_rank
        if isinstance(requested_color_rank, str)
        else rank_keys[0]
        if rank_keys
        else None
    )
    if color_rank is not None and color_rank not in rank_keys:
        raise ValueError(
            f"{component_id}: color_rank {color_rank!r} is not "
            f"declared; available ranks are {rank_keys!r}"
        )

    prefix = profile_scope_html(report)
    suffix = paragraph(_SUNBURST_EXPLANATION)
    if color_rank is not None:
        suffix += paragraph(
            f"Colors are assigned at rank {color_rank!r} and inherited "
            "by descendants. Branches without that rank and unknown "
            "taxonomy use muted color. The categorical palette cycles."
        )
    suffix += reconciliation_html(report)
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
    if color_rank is None:
        return RenderedComponent.unavailable(
            f"{component_id}: this profile declares no taxonomy ranks."
        )

    figure, description, binding = build_sunburst(
        context.theme,
        report,
        color_rank=color_rank,
    )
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


def render_multi_abundance(
    context: RenderContext,
    _info: PlacementInfo,
    parameters: ComponentParameters,
) -> RenderedComponent:
    """Compare dimension-selected profiles without normalization."""
    component_id = "bio.taxonomy_multi_abundance"
    common = parse_parameters(
        component_id,
        parameters,
        supports_table=False,
        extra_parameters=frozenset({"dimension", "axis", "rank", "top_n"}),
    )

    top_n = parameters.get("top_n", 10)
    if isinstance(top_n, bool) or not isinstance(top_n, int) or top_n <= 0:
        raise ValueError(f"{component_id}: top_n must be a positive integer")

    requested_rank = parameters.get("rank")
    if "rank" in parameters and (
        not isinstance(requested_rank, str) or not requested_rank.strip()
    ):
        raise ValueError(f"{component_id}: rank must be a non-empty rank key")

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

    included = sum(sample.report is not None for sample in samples)
    if included == 0:
        return RenderedComponent.unavailable(unavailable_message(component_id, samples))
    if included < 2:
        return RenderedComponent.unavailable(
            f"{component_id}: comparison requires at least two "
            f"available profiles; got {included}."
        )

    comparison = build_comparison(samples, top_n=top_n)
    if not comparison.ranks:
        return RenderedComponent.unavailable(
            f"{component_id}: selected profiles declare no taxonomy ranks."
        )

    initial_rank = (
        requested_rank if isinstance(requested_rank, str) else comparison.ranks[0].rank
    )
    if initial_rank not in tuple(rank.rank for rank in comparison.ranks):
        raise ValueError(
            f"{component_id}: rank {initial_rank!r} is not declared; "
            f"available ranks are "
            f"{tuple(rank.rank for rank in comparison.ranks)!r}"
        )

    prefix = availability_html(samples)
    prefix += paragraph(
        f"Units: {comparison.units}. "
        f"Denominator: {comparison.denominator}. "
        f"Alignment: {comparison.identity_policy}."
    )
    suffix = paragraph(
        f"Each rank retains up to {top_n} assigned taxa, ordered by "
        "summed established abundance across included profiles. "
        "Remaining assigned taxa form Other assigned taxa; unresolved "
        "and unknown categories remain separate. "
        "Established portions are used for selection only, not as "
        "substitutes for incomplete abundances. Absent categories are "
        "not assumed to be zero. Established category values are plotted "
        "even when other displayed categories are absent or unavailable. "
        "A baseline cross marks incomplete composition; a partial stack "
        "is not a complete profile total. Missing values are not replaced "
        "with established lower bounds. "
        "Values are not normalized. Matching denominator labels do not "
        "imply equal sequencing depth or database coverage. "
        "Assigned colors use a cyclic palette; unresolved, unknown, "
        "and Other categories use muted color."
    )
    for sample in comparison.samples:
        assert sample.report is not None
        suffix += paragraph(
            f"{sample.address.binding.value}: profile coverage is "
            f"{sample.report.profile.completeness}."
        )
        suffix += reconciliation_html(sample.report)

    figure, description, binding = build_multi_abundance(
        context.theme,
        comparison,
        initial_rank=initial_rank,
    )
    result = RenderedComponent.from_figure(
        figure,
        description=description,
        theme=binding,
    )
    assert result.html is not None
    return replace(
        result,
        html=_wrap(prefix + result.html + suffix, common.caption),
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
        css=BIO_TABLE_CSS,
        js=BIO_TABLE_JS,
    ),
    ReportComponent(
        id="bio.taxonomy_sunburst",
        title="Taxonomy sunburst",
        description="One supplied taxonomy composition and its hierarchy.",
        render=render_sunburst,
        chrome=ComponentChrome.CARD,
        css=BIO_CSS,
    ),
    ReportComponent(
        id="bio.taxonomy_multi_abundance",
        title="Multi-profile taxonomy abundance",
        description=("Rank-switching abundance comparison across selected profiles."),
        render=render_multi_abundance,
        chrome=ComponentChrome.CARD,
        css=BIO_CSS,
    ),
)
