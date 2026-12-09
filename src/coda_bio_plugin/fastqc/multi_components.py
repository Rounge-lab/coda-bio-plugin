"""Additive multi-FastQC comparison component declarations."""

import html
from collections.abc import Callable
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

from ..shared.assets import load_css
from ..shared.component_assets import BIO_TABLE_CSS, BIO_TABLE_JS
from ..shared.rendering import caption_html, disclosure_html
from . import multi_figures
from .multi_figures import MultiFigureBuilder
from .multi_parameters import MultiRenderSpec, parse_multi_parameters
from .multi_rendering import (
    SampleModule,
    SampleReport,
    read_cohort,
    select_modules,
)
from .multi_tables import (
    basic_statistics_html,
    overrepresented_sequences_html,
    overview_html,
)
from .rendering import STATUS_PRESENTATION, table_html

_NAMESPACE: Final[str] = "coda-bio"
_MULTI_CSS: Final[str] = (
    BIO_TABLE_CSS
    + "\n"
    + load_css(
        "coda_bio_plugin",
        "assets/fastqc_multi.css",
        distribution="coda-bio-plugin",
    )
)

type TableBuilder = Callable[
    [RenderContext, tuple[SampleReport, ...]],
    str,
]
type ComponentRenderer = Callable[
    [RenderContext, PlacementInfo, ComponentParameters],
    RenderedComponent,
]


def _load(
    context: RenderContext,
    component_id: str,
    parameters: ComponentParameters,
    *,
    supports_table: bool,
) -> tuple[MultiRenderSpec, tuple[SampleReport, ...]]:
    spec = parse_multi_parameters(
        context,
        component_id,
        parameters,
        supports_table=supports_table,
    )
    return spec, read_cohort(context, component_id, spec)


def _unavailable_message(
    component_id: str,
    cohort: tuple[SampleReport, ...],
) -> str:
    findings = "; ".join(
        f"{sample.address.binding.value!r}: {sample.unavailable}"
        for sample in cohort
        if sample.unavailable is not None
    )
    return f"{component_id}: no selected FastQC artifacts are available. {findings}"


def _module_unavailable_message(
    component_id: str,
    samples: tuple[SampleModule, ...],
) -> str:
    findings = "; ".join(
        f"{sample.sample.address.binding.value!r}: {sample.unavailable}"
        for sample in samples
        if sample.unavailable is not None
    )
    return f"{component_id}: no selected samples carry the required module. {findings}"


def _status_html(status: str) -> str:
    _, token, label = STATUS_PRESENTATION[status]
    return (
        '<span class="coda-bio-fastqc-multi__status" '
        f'style="border-left-color: var(--coda-{token});">'
        f"{html.escape(label)}</span>"
    )


def _artifact_notices(cohort: tuple[SampleReport, ...]) -> str:
    items = [
        "<li>"
        f"{html.escape(sample.address.binding.value)}: Unavailable — "
        f"{html.escape(sample.unavailable or 'Artifact unavailable')}"
        "</li>"
        for sample in cohort
        if sample.report is None
    ]
    if not items:
        return ""
    return (
        '<ul class="coda-bio-fastqc-multi__samples" '
        'aria-label="Unavailable samples">'
        f"{''.join(items)}</ul>"
    )


def _module_notices(samples: tuple[SampleModule, ...]) -> str:
    """Show statuses and distinguish unavailable modules from empty results."""
    items = []
    for sample in samples:
        label = html.escape(sample.sample.address.binding.value)
        module = sample.module
        if module is None:
            items.append(
                f"<li>{label}: Unavailable — "
                f"{html.escape(sample.unavailable or 'Module unavailable')}</li>"
            )
        else:
            empty = " — This module contains no data rows." if not module.rows else ""
            items.append(f"<li>{label}{_status_html(module.status)}{empty}</li>")
    return (
        '<ul class="coda-bio-fastqc-multi__samples" '
        'aria-label="Sample module statuses">'
        f"{''.join(items)}</ul>"
    )


def _module_metadata(
    context: RenderContext,
    samples: tuple[SampleModule, ...],
) -> str:
    """Preserve all supplied metadata separately from optional data tables."""
    rows = tuple(
        (
            sample.sample.address.binding.value,
            key,
            value,
        )
        for sample in samples
        if sample.module is not None
        for key, value in sample.module.metadata
    )
    if not rows:
        return ""
    return "<h4>Reported module metadata</h4>" + table_html(
        context, ("Sample", "Measure", "Value"), rows
    )


def _complete_tables(
    context: RenderContext,
    samples: tuple[SampleModule, ...],
) -> str:
    """Keep every supplied column, including additional recognized columns."""
    sections = []
    for sample in samples:
        module = sample.module
        if module is None:
            continue
        label = html.escape(sample.sample.address.binding.value)
        table = table_html(context, module.header, module.rows) if module.header else ""
        empty = (
            '<p class="coda-bio__empty">This module contains no data rows.</p>'
            if not module.rows
            else ""
        )
        sections.append(f"<h4>{label}</h4>{table}{empty}")
    return disclosure_html(
        context,
        "Complete reported data tables",
        "".join(sections),
        namespace=_NAMESPACE,
    )


def _wrap(body: str, spec: MultiRenderSpec) -> str:
    return (
        '<div class="coda-bio coda-bio-fastqc-multi">'
        f"{body}"
        f"{caption_html(spec.caption, namespace=_NAMESPACE)}"
        "</div>"
    )


def _render_table(
    context: RenderContext,
    parameters: ComponentParameters,
    *,
    component_id: str,
    builder: TableBuilder,
    module_name: str | None,
) -> RenderedComponent:
    spec, cohort = _load(
        context,
        component_id,
        parameters,
        supports_table=False,
    )
    if not any(sample.report is not None for sample in cohort):
        return RenderedComponent.unavailable(_unavailable_message(component_id, cohort))

    notices = _artifact_notices(cohort)
    if module_name is not None:
        samples = select_modules(component_id, cohort, module_name)
        if not any(sample.module is not None for sample in samples):
            return RenderedComponent.unavailable(
                _module_unavailable_message(component_id, samples)
            )
        notices = _module_notices(samples)

    return RenderedComponent.from_html(_wrap(notices + builder(context, cohort), spec))


def _render_chart(
    context: RenderContext,
    parameters: ComponentParameters,
    *,
    component_id: str,
    module_name: str,
    builder: MultiFigureBuilder,
    explanation: str,
) -> RenderedComponent:
    spec, cohort = _load(
        context,
        component_id,
        parameters,
        supports_table=True,
    )
    samples = select_modules(component_id, cohort, module_name)
    if not any(sample.module is not None for sample in samples):
        return RenderedComponent.unavailable(
            _module_unavailable_message(component_id, samples)
        )

    prefix = _module_notices(samples) + _module_metadata(context, samples)
    suffix = (
        f'<p class="coda-bio__explanation">{html.escape(explanation)}</p>'
        if explanation
        else ""
    )
    if spec.include_table:
        suffix += _complete_tables(context, samples)

    if not any(sample.module is not None and sample.module.rows for sample in samples):
        return RenderedComponent.from_html(_wrap(prefix + suffix, spec))

    figure, description, binding = builder(context.theme, samples)
    result = RenderedComponent.from_figure(
        figure,
        description=description,
        theme=binding,
    )
    assert result.html is not None
    return replace(
        result,
        html=_wrap(prefix + result.html + suffix, spec),
    )


def _table_renderer(
    component_id: str,
    builder: TableBuilder,
    module_name: str | None,
) -> ComponentRenderer:
    def render(
        context: RenderContext,
        _info: PlacementInfo,
        parameters: ComponentParameters,
    ) -> RenderedComponent:
        return _render_table(
            context,
            parameters,
            component_id=component_id,
            builder=builder,
            module_name=module_name,
        )

    return render


def _chart_renderer(
    component_id: str,
    module_name: str,
    builder: MultiFigureBuilder,
    explanation: str = "",
) -> ComponentRenderer:
    def render(
        context: RenderContext,
        _info: PlacementInfo,
        parameters: ComponentParameters,
    ) -> RenderedComponent:
        return _render_chart(
            context,
            parameters,
            component_id=component_id,
            module_name=module_name,
            builder=builder,
            explanation=explanation,
        )

    return render


def _component(
    component_id: str,
    title: str,
    description: str,
    render: ComponentRenderer,
) -> ReportComponent:
    return ReportComponent(
        id=component_id,
        title=title,
        description=description,
        render=render,
        chrome=ComponentChrome.CARD,
        css=_MULTI_CSS,
        js=BIO_TABLE_JS,
    )


_TABLES: Final[tuple[ReportComponent, ...]] = (
    _component(
        "bio.fastqc_multi_overview",
        "Multi-sample FastQC overview",
        "Reported standard module statuses across selected samples.",
        _table_renderer(
            "bio.fastqc_multi_overview",
            overview_html,
            None,
        ),
    ),
    _component(
        "bio.fastqc_multi_basic_statistics",
        "Multi-sample FastQC general statistics",
        "Reported basic statistics and derived duplication percentages.",
        _table_renderer(
            "bio.fastqc_multi_basic_statistics",
            basic_statistics_html,
            "Basic Statistics",
        ),
    ),
    _component(
        "bio.fastqc_multi_overrepresented_sequences",
        "Multi-sample overrepresented sequences",
        "Complete reported overrepresented-sequence rows by sample.",
        _table_renderer(
            "bio.fastqc_multi_overrepresented_sequences",
            overrepresented_sequences_html,
            "Overrepresented sequences",
        ),
    ),
)

_CHART_DEFINITIONS: Final[tuple[tuple[str, str, str, MultiFigureBuilder, str], ...]] = (
    (
        "per_base_sequence_quality",
        "Per base sequence quality",
        "Reported mean per-base quality across selected samples.",
        multi_figures.build_per_base_sequence_quality,
        "Lines show reported means, not complete quality distributions. "
        "Background bands are presentation guides, not QC decisions. "
        "Exact supplied bins are preserved; absent bins remain gaps.",
    ),
    (
        "per_sequence_quality_scores",
        "Per sequence quality scores",
        "Reported sequence quality counts across selected samples.",
        multi_figures.build_per_sequence_quality_scores,
        "Counts are reported values and are not normalized across samples.",
    ),
    (
        "per_base_sequence_content",
        "Per base sequence content",
        "Per-nucleotide percentage heatmaps across selected samples.",
        multi_figures.build_per_base_sequence_content,
        "Each nucleotide uses a common 0–100 percentage scale. "
        "Blank cells indicate absent exact bins, not zero.",
    ),
    (
        "per_sequence_gc_content",
        "Per sequence GC content",
        "Reported GC distributions across selected samples.",
        multi_figures.build_per_sequence_gc_content,
        "Counts are reported values and are not normalized across samples.",
    ),
    (
        "per_base_n_content",
        "Per base N content",
        "Reported per-base N percentages across selected samples.",
        multi_figures.build_per_base_n_content,
        "The numeric scale is 0–100 percent. Missing bins remain blank.",
    ),
    (
        "sequence_length_distribution",
        "Sequence Length Distribution",
        "Reported sequence length counts across selected samples.",
        multi_figures.build_sequence_length_distribution,
        "Exact supplied length bins are preserved without rebinning. "
        "Counts are not normalized; absent bins remain gaps.",
    ),
    (
        "sequence_duplication_levels",
        "Sequence Duplication Levels",
        "Reported total and deduplicated percentages across selected samples.",
        multi_figures.build_sequence_duplication_levels,
        "Total and deduplicated percentages are separate views. "
        "Reported metadata is preserved below the sample statuses.",
    ),
    (
        "adapter_content",
        "Adapter Content",
        "Adapter-specific percentage heatmaps across selected samples.",
        multi_figures.build_adapter_content,
        "Each adapter uses a common 0–100 percentage scale. "
        "Absent adapter columns and missing bins remain blank, not zero.",
    ),
)

FASTQC_MULTI_COMPONENTS: Final[tuple[ReportComponent, ...]] = _TABLES + tuple(
    _component(
        f"bio.fastqc_multi_{suffix}",
        f"Multi-sample {module_name}",
        description,
        _chart_renderer(
            f"bio.fastqc_multi_{suffix}",
            module_name,
            builder,
            explanation,
        ),
    )
    for suffix, module_name, description, builder, explanation in _CHART_DEFINITIONS
)
