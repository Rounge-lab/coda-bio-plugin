"""Dedicated CheckV cohort summaries and pooled chart rendering."""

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

from ..shared.component_assets import BIO_TABLE_JS
from ..shared.rendering import disclosure_html
from .cohort import (
    SampleReport,
    pooled_data,
    read_cohort,
    unavailable_message,
)
from .components import (
    _COLOR_EXPLANATION,
    _METHOD_EXPLANATION,
    _NAMESPACE,
    _TABLE_EXPLANATION,
    CHECKV_CSS,
    _overview_stats_html,
    _paragraph,
    _spec,
    _wrap,
)
from .figures import (
    build_completeness_contamination,
    build_length_by_quality,
)
from .multi_figures import build_percentages
from .multi_tables import (
    counts_table_html,
    source_table_html,
)

_TOTALS_EXPLANATION: Final[str] = (
    "Totals sum sequence records across included artifacts. Sequences "
    "shared between artifacts may be counted more than once. Available "
    "empty artifacts count as included samples; unavailable artifacts do not."
)
_PERCENTAGE_EXPLANATION: Final[str] = (
    "Percentages use all sequence records within each sample. Empty "
    "artifacts have undefined percentages and are omitted from the chart."
)


def _availability_notice(samples: tuple[SampleReport, ...]) -> str:
    included = sum(sample.report is not None for sample in samples)
    body = _paragraph(f"Included {included} of {len(samples)} selected samples.")
    missing = [
        sample.address.binding.value for sample in samples if sample.report is None
    ]
    if missing:
        body += _paragraph("Unavailable samples omitted: " + ", ".join(missing) + ".")
    return body


def _render_multi(
    context: RenderContext,
    parameters: ComponentParameters,
    *,
    view: str,
) -> RenderedComponent:
    component_id = {
        "overview": "bio.checkv_multi_overview",
        "methods": "bio.checkv_multi_completeness_methods",
        "source": "bio.checkv_multi_quality_summary",
    }[view]
    spec = _spec(component_id, parameters, multi=True)
    try:
        samples = read_cohort(context, component_id, parameters, spec)
    except ArtifactUnavailableError as exc:
        return RenderedComponent.unavailable(str(exc))
    if not any(sample.report is not None for sample in samples):
        return RenderedComponent.unavailable(unavailable_message(component_id, samples))

    dimension = parameters["dimension"]
    assert isinstance(dimension, str)
    included = sum(sample.report is not None for sample in samples)
    availability = _availability_notice(samples)

    if view == "source":
        body = (
            availability
            + source_table_html(context, samples, spec.policy, dimension)
            + _paragraph(
                _TABLE_EXPLANATION
                + " Column not supplied marks a column absent from that "
                "artifact; it is distinct from reported NA or empty text."
            )
        )
        return RenderedComponent.from_html(_wrap(body, spec))

    methods = view == "methods"
    prefix = availability
    if not methods:
        prefix = (
            _overview_stats_html(
                pooled_data(samples),
                samples_included=included,
            )
            + _paragraph(_TOTALS_EXPLANATION)
            + prefix
        )
    prefix += counts_table_html(
        context,
        samples,
        spec.policy,
        dimension,
        methods=methods,
    )
    explanation = _paragraph(
        (_METHOD_EXPLANATION if methods else _COLOR_EXPLANATION)
        + " "
        + _PERCENTAGE_EXPLANATION
        + (
            " Method colors identify literal reported methods, not quality."
            if methods
            else ""
        )
    )

    if not any(sample.report is not None and sample.report.rows for sample in samples):
        return RenderedComponent.from_html(
            _wrap(
                prefix
                + _paragraph("No included artifacts contain sequence rows.", empty=True)
                + explanation,
                spec,
            )
        )

    figure, description, binding = build_percentages(
        context.theme,
        samples,
        dimension,
        methods=methods,
    )
    result = RenderedComponent.from_figure(
        figure,
        description=description,
        theme=binding,
    )
    assert result.html is not None
    return replace(
        result,
        html=_wrap(prefix + result.html + explanation, spec),
    )


def render_multi_overview(
    context: RenderContext,
    _info: PlacementInfo,
    parameters: ComponentParameters,
) -> RenderedComponent:
    return _render_multi(context, parameters, view="overview")


def render_multi_methods(
    context: RenderContext,
    _info: PlacementInfo,
    parameters: ComponentParameters,
) -> RenderedComponent:
    return _render_multi(context, parameters, view="methods")


def render_multi_source(
    context: RenderContext,
    _info: PlacementInfo,
    parameters: ComponentParameters,
) -> RenderedComponent:
    return _render_multi(context, parameters, view="source")


def render_pooled_chart(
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
    spec = _spec(
        component_id,
        parameters,
        chart=True,
        length=length,
        multi=True,
    )
    try:
        samples = read_cohort(context, component_id, parameters, spec)
    except ArtifactUnavailableError as exc:
        return RenderedComponent.unavailable(str(exc))
    if not any(sample.report is not None for sample in samples):
        return RenderedComponent.unavailable(unavailable_message(component_id, samples))

    dimension = parameters["dimension"]
    assert isinstance(dimension, str)
    data = pooled_data(samples)
    required = (spec.length_field,) if length else ("completeness", "contamination")
    notices = []
    included_total = 0
    for sample in samples:
        if sample.report is None:
            continue
        included = sum(
            all(
                sample.report.cell(row, column).number is not None
                for column in required
            )
            for row in sample.report.rows
        )
        included_total += included
        notices.append(
            _paragraph(
                f"{sample.address.binding.value}: plotted {included} of "
                f"{len(sample.report.rows)} sequence records; "
                f"{len(sample.report.rows) - included} lack required values."
            )
        )
    prefix = _availability_notice(samples)
    notice = _paragraph(
        f"Plotted {included_total} of {len(data.rows)} pooled sequence records."
    ) + "".join(notices)
    disclosure = ""
    if not length and spec.common.include_table:
        disclosure = disclosure_html(
            context,
            "Complete source data",
            source_table_html(context, samples, spec.policy, dimension)
            + _paragraph(
                _TABLE_EXPLANATION
                + " Column not supplied is distinct from reported NA or empty text."
            ),
            namespace=_NAMESPACE,
        )
    if not included_total:
        return RenderedComponent.from_html(
            _wrap(
                prefix
                + _paragraph(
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
            data,
            kind=spec.kind,
            group_by=spec.group_by,
            length_field=spec.length_field,
            sample_labels=data.labels,
        )
        explanation = _paragraph(
            "Lengths are converted from bp to kbp for plotting only. "
            "Distributions pool sequence records without deduplication "
            "or sample-level reweighting; samples with more records "
            "contribute more observations. Grouped series represent "
            "CheckV's reported provirus status."
        ) + _paragraph(description)
    else:
        figure, description, binding = build_completeness_contamination(
            context.theme,
            data,
            group_by=spec.group_by,
            sample_labels=data.labels,
        )
        explanation = _paragraph(
            _METHOD_EXPLANATION
            + " "
            + _COLOR_EXPLANATION
            + " Records are pooled without deduplication. Identical "
            "coordinates may overlap; plotted values are not jittered."
        )

    result = RenderedComponent.from_figure(
        figure,
        description=description,
        theme=binding,
    )
    assert result.html is not None
    return replace(
        result,
        html=_wrap(
            prefix + result.html + notice + explanation + disclosure,
            spec,
        ),
    )


CHECKV_MULTI_COMPONENTS: Final[tuple[ReportComponent, ...]] = (
    ReportComponent(
        id="bio.checkv_multi_overview",
        title="Multi-sample CheckV overview",
        description="Summed record totals and per-sample reported quality categories.",
        render=render_multi_overview,
        chrome=ComponentChrome.CARD,
        css=CHECKV_CSS,
        js=BIO_TABLE_JS,
    ),
    ReportComponent(
        id="bio.checkv_multi_completeness_methods",
        title="Multi-sample CheckV completeness methods",
        description="Per-sample counts and percentages of reported estimation methods.",
        render=render_multi_methods,
        chrome=ComponentChrome.CARD,
        css=CHECKV_CSS,
        js=BIO_TABLE_JS,
    ),
    ReportComponent(
        id="bio.checkv_multi_quality_summary",
        title="Multi-sample CheckV quality summary",
        description="Complete source records with sample identity and availability.",
        render=render_multi_source,
        chrome=ComponentChrome.CARD,
        css=CHECKV_CSS,
        js=BIO_TABLE_JS,
    ),
)
