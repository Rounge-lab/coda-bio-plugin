"""CheckV overview, methods, source table, and figure components."""

import html
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from .cohort import FigureData

from workflow_coda.components import (
    ComponentChrome,
    ComponentParameters,
    PlacementInfo,
    RenderedComponent,
    ReportComponent,
)
from workflow_coda.context import RenderContext
from workflow_coda.errors import ArtifactReadError, ArtifactUnavailableError

from ..shared.assets import load_css
from ..shared.component_assets import BIO_TABLE_CSS, BIO_TABLE_JS
from ..shared.rendering import (
    RenderSpec,
    TablePolicy,
    caption_html,
    disclosure_html,
    parse_parameters,
    parse_table_policy,
)
from .figures import (
    GroupBy,
    LengthField,
    PlotKind,
    build_completeness_contamination,
    build_length_by_quality,
)
from .parser import FORMAT, CheckvParseError, CheckvReport, parse_checkv
from .tables import methods_table_html, quality_table_html, source_table_html

_TABLE_PARAMETERS: Final[frozenset[str]] = frozenset(
    {"max_visible_rows", "copy_rows", "round_digits"}
)
_NAMESPACE: Final[str] = "coda-bio"
CHECKV_CSS: Final[str] = (
    BIO_TABLE_CSS
    + "\n"
    + load_css(
        "coda_bio_plugin",
        "assets/checkv.css",
        distribution="coda-bio-plugin",
    )
)
_METHOD_EXPLANATION: Final[str] = (
    "Method labels are reported by CheckV. HMM-based lower bounds and "
    "AAI-based estimates are not interchangeable point estimates."
)
_COLOR_EXPLANATION: Final[str] = (
    "Quality colors indicate reported CheckV quality categories, "
    "not artifact verification outcomes."
)
_TABLE_EXPLANATION: Final[str] = (
    "Bars show numeric magnitude, not a QC judgment. Completeness and "
    "contamination bars use a 0–100 scale; other numeric bars use the "
    "largest available value in their column. Kmer frequency is not a "
    "percentage. NA means unavailable, not zero. Numeric columns retain "
    "numeric sorting when values are unavailable; unavailable values "
    "sort last."
)


@dataclass(frozen=True, slots=True)
class CheckvSpec:
    """Validated common table and chart configuration."""

    common: RenderSpec
    policy: TablePolicy
    group_by: GroupBy = "none"
    kind: PlotKind = "box"
    length_field: LengthField = "contig_length"


def _choice(
    component_id: str,
    parameters: ComponentParameters,
    name: str,
    choices: tuple[str, ...],
    default: str,
) -> str:
    value = parameters.get(name, default)
    if not isinstance(value, str) or value not in choices:
        raise ValueError(
            f"{component_id}: parameter {name!r} must be one of "
            f"{choices!r}, got {value!r}"
        )
    return value


def _spec(
    component_id: str,
    parameters: ComponentParameters,
    *,
    chart: bool = False,
    length: bool = False,
    multi: bool = False,
) -> CheckvSpec:
    extra = frozenset() if length else _TABLE_PARAMETERS
    if chart:
        extra |= {"group_by"}
    if length:
        extra |= {"kind", "length_field"}
    if multi:
        extra |= {"dimension", "axis"}
    common = parse_parameters(
        component_id,
        parameters,
        supports_table=chart and not length,
        extra_parameters=extra,
    )
    if not multi and ("{" in common.artifact_type or "}" in common.artifact_type):
        raise ValueError(
            f"{component_id}: artifact placeholders require an explicit "
            "'dimension' parameter"
        )
    policy = (
        parse_table_policy(component_id, parameters) if not length else TablePolicy()
    )

    group_by: GroupBy = "none"
    kind: PlotKind = "box"
    length_field: LengthField = "contig_length"
    if chart:
        selected = _choice(
            component_id, parameters, "group_by", ("none", "provirus"), "none"
        )
        group_by = "provirus" if selected == "provirus" else "none"
    if length:
        selected_kind = _choice(
            component_id, parameters, "kind", ("box", "violin"), "box"
        )
        kind = "violin" if selected_kind == "violin" else "box"
        selected_field = _choice(
            component_id,
            parameters,
            "length_field",
            ("contig_length", "proviral_length"),
            "contig_length",
        )
        length_field = (
            "proviral_length"
            if selected_field == "proviral_length"
            else "contig_length"
        )
        if length_field == "proviral_length" and group_by == "provirus":
            raise ValueError(
                f"{component_id}: length_field 'proviral_length' cannot "
                "be combined with group_by 'provirus'"
            )
    return CheckvSpec(common, policy, group_by, kind, length_field)


def _read(
    context: RenderContext,
    component_id: str,
    spec: CheckvSpec,
) -> CheckvReport:
    artifact = context.store.require(spec.common.artifact_type)
    declaration = artifact.declaration
    if declaration.format != FORMAT:
        raise ValueError(
            f"{component_id}: artifact {spec.common.artifact_type!r} has "
            f"format {declaration.format!r}; expected {FORMAT!r}"
        )
    text = artifact.read_text()
    try:
        return parse_checkv(text)
    except CheckvParseError as exc:
        raise ArtifactReadError(
            f"{component_id}: artifact {declaration.id!r} "
            f"({spec.common.artifact_type!r}) is not valid {FORMAT}: {exc}"
        ) from exc


def _paragraph(text: str, *, empty: bool = False) -> str:
    css_class = "coda-bio__empty" if empty else "coda-bio__explanation"
    return f'<p class="{css_class}">{html.escape(text)}</p>'


def _wrap(body: str, spec: CheckvSpec) -> str:
    return (
        '<div class="coda-bio coda-bio-checkv">'
        f"{body}"
        f"{caption_html(spec.common.caption, namespace=_NAMESPACE)}</div>"
    )


def _overview_stats_html(
    report: FigureData,
    *,
    samples_included: int | None = None,
) -> str:
    """Render derived headline statistics as unstatused KPI-style tiles."""
    total_length = sum(
        report.cell(row, "contig_length").number or 0 for row in report.rows
    )
    items: tuple[tuple[str, int | float], ...] = (
        ("Total sequences", len(report.rows)),
        ("Total contig length (bp)", total_length),
        (
            "Reported proviruses",
            sum(report.cell(row, "provirus").text == "Yes" for row in report.rows),
        ),
        (
            "Sequences with available completeness",
            sum(
                report.cell(row, "completeness").number is not None
                for row in report.rows
            ),
        ),
        (
            "Sequences with warnings",
            sum(bool(report.cell(row, "warnings").text.strip()) for row in report.rows),
        ),
    )
    if samples_included is not None:
        items = (("Samples included", samples_included), *items)
    return (
        '<dl class="coda-bio-checkv__stats">'
        + "".join(
            '<div class="coda-bio-checkv__stat">'
            f'<dt class="coda-bio-checkv__stat-title">'
            f"{html.escape(label)}</dt>"
            f'<dd class="coda-bio-checkv__stat-value">'
            f"{html.escape(str(value))}</dd>"
            "</div>"
            for label, value in items
        )
        + "</dl>"
    )


def _render_table_component(
    context: RenderContext,
    parameters: ComponentParameters,
    *,
    component_id: str,
    view: str,
) -> RenderedComponent:
    spec = _spec(component_id, parameters)
    try:
        report = _read(context, component_id, spec)
    except ArtifactUnavailableError as exc:
        return RenderedComponent.unavailable(str(exc))

    if view == "overview":
        body = (
            _overview_stats_html(report)
            + quality_table_html(context, report, spec.policy)
            + _paragraph(
                _COLOR_EXPLANATION + " Count bars share the largest category count; "
                "percentage bars use a 0–100 scale."
            )
        )
    elif view == "methods":
        body = methods_table_html(context, report, spec.policy) + _paragraph(
            _METHOD_EXPLANATION
            + " Percentages use all supplied sequences, including those "
            "with unavailable methods. Bars show magnitude, not quality."
        )
    else:
        body = source_table_html(context, report, spec.policy) + _paragraph(
            _TABLE_EXPLANATION
        )
    if not report.rows:
        body += _paragraph("This artifact contains no sequence rows.", empty=True)
    return RenderedComponent.from_html(_wrap(body, spec))


def render_overview(
    context: RenderContext,
    _info: PlacementInfo,
    parameters: ComponentParameters,
) -> RenderedComponent:
    return _render_table_component(
        context,
        parameters,
        component_id="bio.checkv_overview",
        view="overview",
    )


def render_completeness_methods(
    context: RenderContext,
    _info: PlacementInfo,
    parameters: ComponentParameters,
) -> RenderedComponent:
    return _render_table_component(
        context,
        parameters,
        component_id="bio.checkv_completeness_methods",
        view="methods",
    )


def render_quality_summary(
    context: RenderContext,
    _info: PlacementInfo,
    parameters: ComponentParameters,
) -> RenderedComponent:
    return _render_table_component(
        context,
        parameters,
        component_id="bio.checkv_quality_summary",
        view="source",
    )


def _render_chart(
    context: RenderContext,
    parameters: ComponentParameters,
    *,
    length: bool,
) -> RenderedComponent:
    component_id = (
        "bio.checkv_length_by_quality"
        if length
        else "bio.checkv_completeness_contamination"
    )
    if "dimension" in parameters:
        # Lazy import avoids a cycle with the shared CheckV renderer helpers.
        from .multi_components import render_pooled_chart

        return render_pooled_chart(context, parameters, length=length)

    if "axis" in parameters:
        raise ValueError(f"{component_id}: parameter 'axis' requires 'dimension'")
    spec = _spec(component_id, parameters, chart=True, length=length)
    try:
        report = _read(context, component_id, spec)
    except ArtifactUnavailableError as exc:
        return RenderedComponent.unavailable(str(exc))

    required = (spec.length_field,) if length else ("completeness", "contamination")
    included = sum(
        all(report.cell(row, column).number is not None for column in required)
        for row in report.rows
    )
    notice = _paragraph(
        f"Plotted {included} of {len(report.rows)} sequences; "
        f"{len(report.rows) - included} have unavailable "
        + (f"{spec.length_field}." if length else "completeness or contamination.")
    )
    disclosure = ""
    if not length and spec.common.include_table:
        disclosure = disclosure_html(
            context,
            "Complete source data",
            source_table_html(context, report, spec.policy)
            + _paragraph(_TABLE_EXPLANATION),
            namespace=_NAMESPACE,
        )
    if not included:
        return RenderedComponent.from_html(
            _wrap(
                _paragraph(
                    "No sequences have the values required for this chart.",
                    empty=True,
                )
                + notice
                + disclosure,
                spec,
            )
        )

    if length:
        figure, description, binding = build_length_by_quality(
            context.theme,
            report,
            kind=spec.kind,
            group_by=spec.group_by,
            length_field=spec.length_field,
        )
        explanation = _paragraph(
            "Lengths are converted from bp to kbp for plotting only. "
            "All included observations contribute to the distributions. "
            "Grouped series, when requested, represent CheckV's reported "
            "provirus status."
        )
        # Make the category/group sample sizes available as visible text too.
        explanation += _paragraph(description)
    else:
        figure, description, binding = build_completeness_contamination(
            context.theme, report, group_by=spec.group_by
        )
        explanation = _paragraph(_METHOD_EXPLANATION + " " + _COLOR_EXPLANATION)

    result = RenderedComponent.from_figure(
        figure,
        description=description,
        theme=binding,
    )
    assert result.html is not None
    return replace(
        result,
        html=_wrap(
            result.html + notice + explanation + disclosure,
            spec,
        ),
    )


def render_length_by_quality(
    context: RenderContext,
    _info: PlacementInfo,
    parameters: ComponentParameters,
) -> RenderedComponent:
    return _render_chart(context, parameters, length=True)


def render_completeness_contamination(
    context: RenderContext,
    _info: PlacementInfo,
    parameters: ComponentParameters,
) -> RenderedComponent:
    return _render_chart(context, parameters, length=False)


CHECKV_COMPONENTS: Final[tuple[ReportComponent, ...]] = (
    ReportComponent(
        id="bio.checkv_overview",
        title="CheckV overview",
        description="Sequence totals and reported CheckV quality categories.",
        render=render_overview,
        chrome=ComponentChrome.CARD,
        css=CHECKV_CSS,
        js=BIO_TABLE_JS,
    ),
    ReportComponent(
        id="bio.checkv_completeness_methods",
        title="CheckV completeness methods",
        description="Counts of reported completeness estimation methods.",
        render=render_completeness_methods,
        chrome=ComponentChrome.CARD,
        css=CHECKV_CSS,
        js=BIO_TABLE_JS,
    ),
    ReportComponent(
        id="bio.checkv_length_by_quality",
        title="CheckV length by quality",
        description="Sequence-length distributions by reported CheckV quality.",
        render=render_length_by_quality,
        chrome=ComponentChrome.CARD,
        css=CHECKV_CSS,
        js=BIO_TABLE_JS,
    ),
    ReportComponent(
        id="bio.checkv_completeness_contamination",
        title="CheckV completeness and contamination",
        description="Reported completeness versus contamination.",
        render=render_completeness_contamination,
        chrome=ComponentChrome.CARD,
        css=CHECKV_CSS,
        js=BIO_TABLE_JS,
    ),
    ReportComponent(
        id="bio.checkv_quality_summary",
        title="CheckV quality summary",
        description="Complete sequence-level quality-summary results.",
        render=render_quality_summary,
        chrome=ComponentChrome.CARD,
        css=CHECKV_CSS,
        js=BIO_TABLE_JS,
    ),
)
