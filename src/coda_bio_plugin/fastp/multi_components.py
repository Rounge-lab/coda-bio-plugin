"""Additive multi-fastp comparison components."""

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
from ..shared.figures import FigureResult
from ..shared.rendering import caption_html, disclosure_html
from . import multi_figures, multi_tables
from .figures import filtering_counts
from .multi_parameters import FastpMultiRenderSpec, parse_multi_parameters
from .multi_rendering import SampleReport, SampleSection, read_cohort, select_sections
from .parser import (
    FastpAdapterCutting,
    FastpFilteringResult,
    FastpInsertSize,
    FastpRead,
    FastpReport,
)
from .rendering import curve_table, insert_size_rows, selected_read

_NAMESPACE = "coda-bio"
_CSS: Final[str] = (
    BIO_TABLE_CSS
    + "\n"
    + load_css(
        "coda_bio_plugin",
        "assets/fastp_multi.css",
        distribution="coda-bio-plugin",
    )
)

type Renderer = Callable[
    [RenderContext, PlacementInfo, ComponentParameters],
    RenderedComponent,
]
type TableBuilder = Callable[
    [RenderContext, tuple[SampleReport, ...], FastpMultiRenderSpec],
    str,
]


def _load(
    context: RenderContext,
    component_id: str,
    parameters: ComponentParameters,
    *,
    supports_table: bool = False,
    requires_section: bool = False,
    supports_per_base: bool = False,
) -> tuple[FastpMultiRenderSpec, tuple[SampleReport, ...]]:
    spec = parse_multi_parameters(
        context,
        component_id,
        parameters,
        supports_table=supports_table,
        requires_section=requires_section,
        supports_per_base=supports_per_base,
    )
    return spec, read_cohort(context, component_id, spec)


def _wrap(body: str, spec: FastpMultiRenderSpec) -> str:
    return (
        '<div class="coda-bio coda-bio-fastp-multi">'
        f"{body}{caption_html(spec.caption, namespace=_NAMESPACE)}"
        "</div>"
    )


def _unavailable[T](
    component_id: str,
    samples: tuple[SampleSection[T], ...],
) -> RenderedComponent:
    findings = "; ".join(
        f"{sample.sample.address.binding.value!r}: {sample.unavailable}"
        for sample in samples
        if sample.unavailable is not None
    )
    return RenderedComponent.unavailable(
        f"{component_id}: no selected samples carry the required section. {findings}"
    )


def _empty(message: str) -> str:
    return f'<p class="coda-bio__empty">{html.escape(message)}</p>'


def _chart_result(
    context: RenderContext,
    spec: FastpMultiRenderSpec,
    figure_result: FigureResult | None,
    *,
    metadata: str,
    headers: tuple[str, ...],
    rows: tuple[tuple[str, ...], ...],
    explanation: str,
    empty_message: str,
    additional_table_html: str = "",
) -> RenderedComponent:
    suffix = f'<p class="coda-bio__explanation">{html.escape(explanation)}</p>'
    if spec.include_table:
        suffix += disclosure_html(
            context,
            "Complete reported data",
            additional_table_html
            + multi_tables.plain_table_html(context, headers, rows, spec),
            namespace=_NAMESPACE,
        )

    if figure_result is None:
        return RenderedComponent.from_html(
            _wrap(metadata + _empty(empty_message) + suffix, spec)
        )

    figure, description, binding = figure_result
    result = RenderedComponent.from_figure(
        figure,
        description=description,
        theme=binding,
    )
    assert result.html is not None
    return replace(
        result,
        html=_wrap(metadata + result.html + suffix, spec),
    )


def _table_renderer(
    component_id: str,
    section_name: str,
    selector: Callable[[FastpReport], object | None],
    builder: TableBuilder,
) -> Renderer:
    def render(
        context: RenderContext,
        _info: PlacementInfo,
        parameters: ComponentParameters,
    ) -> RenderedComponent:
        spec, cohort = _load(context, component_id, parameters)
        samples = select_sections(component_id, cohort, section_name, selector)
        if not any(sample.section is not None for sample in samples):
            return _unavailable(component_id, samples)
        return RenderedComponent.from_html(_wrap(builder(context, cohort, spec), spec))

    return render


def render_adapter_cutting(
    context: RenderContext,
    _info: PlacementInfo,
    parameters: ComponentParameters,
) -> RenderedComponent:
    component_id = "bio.fastp_multi_adapter_cutting"
    spec, cohort = _load(context, component_id, parameters)
    samples: tuple[SampleSection[FastpAdapterCutting], ...] = select_sections(
        component_id,
        cohort,
        "adapter_cutting",
        lambda report: report.adapter_cutting,
    )
    if not any(sample.section is not None for sample in samples):
        return _unavailable(component_id, samples)
    return RenderedComponent.from_html(
        _wrap(multi_tables.adapter_cutting_html(context, samples, spec), spec)
    )


def render_filtering_result(
    context: RenderContext,
    _info: PlacementInfo,
    parameters: ComponentParameters,
) -> RenderedComponent:
    component_id = "bio.fastp_multi_filtering_result"
    spec, cohort = _load(context, component_id, parameters, supports_table=True)
    samples: tuple[SampleSection[FastpFilteringResult], ...] = select_sections(
        component_id,
        cohort,
        "filtering_result",
        lambda report: report.filtering_result,
    )
    if not any(sample.section is not None for sample in samples):
        return _unavailable(component_id, samples)

    rows = tuple(
        (sample.sample.address.binding.value, name, str(count))
        for sample in samples
        if sample.section is not None
        for name, count in filtering_counts(sample.section)
    )
    metadata = ""
    if all(count == "0" for _label, _name, count in rows):
        metadata += _empty("All supplied filtering outcome counts are zero.")

    return _chart_result(
        context,
        spec,
        multi_figures.build_filtering_result(context.theme, samples),
        metadata=metadata,
        headers=("Sample", "Filtering outcome", "Reads"),
        rows=rows,
        explanation=(
            "Bars show absolute reported counts, not normalized percentages. "
            "Their sums are not reconciled with summary totals. "
            "Colors identify outcomes, not QC decisions."
        ),
        empty_message="No filtering outcomes.",
        additional_table_html=(
            multi_tables.filtering_metadata_html(context, samples, spec)
            if spec.include_table
            else ""
        ),
    )


def render_insert_size(
    context: RenderContext,
    _info: PlacementInfo,
    parameters: ComponentParameters,
) -> RenderedComponent:
    component_id = "bio.fastp_multi_insert_size"
    spec, cohort = _load(context, component_id, parameters, supports_table=True)
    samples: tuple[SampleSection[FastpInsertSize], ...] = select_sections(
        component_id,
        cohort,
        "insert_size",
        lambda report: report.insert_size,
    )
    if not any(sample.section is not None for sample in samples):
        return _unavailable(component_id, samples)

    has_bins = any(
        sample.section is not None and sample.section.histogram for sample in samples
    )
    rows = tuple(
        (sample.sample.address.binding.value, *row)
        for sample in samples
        if sample.section is not None
        for row in insert_size_rows(sample.section)
    )
    return _chart_result(
        context,
        spec,
        (multi_figures.build_insert_size(context.theme, samples) if has_bins else None),
        metadata=multi_tables.insert_metadata_html(context, samples, spec),
        headers=("Sample", "Insert size (bp)", "Count"),
        rows=rows,
        explanation=(
            "Unknown counts are not plotted as insert-size bins. "
            "Counts are not normalized. Missing histogram tails remain gaps."
        ),
        empty_message="The selected sections contain no histogram bins.",
    )


def _read_selector(
    section_name: str,
) -> Callable[[FastpReport], FastpRead | None]:
    def select(report: FastpReport) -> FastpRead | None:
        return selected_read(report, section_name)

    return select


def _read_groups(
    component_id: str,
    cohort: tuple[SampleReport, ...],
    spec: FastpMultiRenderSpec,
) -> tuple[multi_figures.ReadGroup, ...]:
    """Select explicit read sections without dropping unavailable samples."""
    section_names: tuple[str, ...]
    if spec.section is not None:
        section_names = (spec.section,)
    else:
        assert spec.stage is not None
        section_names = (
            f"read1_{spec.stage}",
            f"read2_{spec.stage}",
        )

    return tuple(
        (
            section_name,
            select_sections(
                component_id,
                cohort,
                section_name,
                _read_selector(section_name),
            ),
        )
        for section_name in section_names
    )


def _curve_renderer(*, content: bool) -> Renderer:
    component_id = (
        "bio.fastp_multi_content_curves"
        if content
        else "bio.fastp_multi_quality_curves"
    )

    def render(
        context: RenderContext,
        _info: PlacementInfo,
        parameters: ComponentParameters,
    ) -> RenderedComponent:
        spec, cohort = _load(
            context,
            component_id,
            parameters,
            supports_table=True,
            requires_section=True,
            supports_per_base=not content,
        )

        groups = _read_groups(component_id, cohort, spec)
        available_groups = tuple(
            (section_name, samples)
            for section_name, samples in groups
            if any(sample.section is not None for sample in samples)
        )
        if not available_groups:
            return _unavailable(
                component_id,
                tuple(
                    sample for _section_name, samples in groups for sample in samples
                ),
            )

        headers: tuple[str, ...] = ()
        rows: list[tuple[str, ...]] = []
        for section_name, samples in available_groups:
            for sample in samples:
                if sample.section is None:
                    continue
                curve_headers, curve_rows = curve_table(
                    sample.section,
                    content=content,
                )
                headers = ("Sample", "Read section", *curve_headers)
                rows.extend(
                    (
                        sample.sample.address.binding.value,
                        section_name,
                        *row,
                    )
                    for row in curve_rows
                )

        has_cycles = any(
            sample.section is not None and sample.section.total_cycles
            for _section_name, samples in available_groups
            for sample in samples
        )
        figure_result: FigureResult | None = None
        if has_cycles:
            if content:
                figure_result = multi_figures.build_content_curves(
                    context.theme,
                    available_groups,
                )
            else:
                figure_result = multi_figures.build_quality_curves(
                    context.theme,
                    available_groups,
                    include_per_base=spec.include_per_base,
                )

        explanation = (
            "Supplied fractions are displayed as percentages on fixed "
            "0–100 scales. GC overlaps C and G; panels are not stacked. "
            "R1 and R2 rows are adjacent within each sample in the same "
            "heatmaps. Missing read sections and cycles remain blank."
            if content
            else (
                "Panels show supplied mean quality"
                + (" and A, T, C, and G quality" if spec.include_per_base else " only")
                + " for each available read on a shared scale. "
                "Missing cycles remain gaps. Background bands match FastQC: "
                "below 20, 20–28, and above 28. These are visual guides, "
                "not producer-reported QC decisions."
            )
        )

        return _chart_result(
            context,
            spec,
            figure_result,
            metadata="",
            headers=headers,
            rows=tuple(rows),
            explanation=explanation,
            empty_message="The selected read sections contain no cycles.",
        )

    return render


def render_read_statistics(
    context: RenderContext,
    _info: PlacementInfo,
    parameters: ComponentParameters,
) -> RenderedComponent:
    """Render the shared read statistics independently of either chart."""
    component_id = "bio.fastp_multi_read_statistics"
    spec, cohort = _load(
        context,
        component_id,
        parameters,
        requires_section=True,
    )
    groups = _read_groups(component_id, cohort, spec)

    if not any(
        sample.section is not None
        for _section_name, samples in groups
        for sample in samples
    ):
        return _unavailable(
            component_id,
            tuple(sample for _section_name, samples in groups for sample in samples),
        )

    body = "".join(
        "<p>Read section: "
        f"{html.escape(section_name.replace('_', ' '))}</p>"
        + multi_tables.read_metadata_html(context, samples, spec)
        for section_name, samples in groups
    )
    return RenderedComponent.from_html(_wrap(body, spec))


def _component(
    component_id: str,
    title: str,
    description: str,
    render: Renderer,
) -> ReportComponent:
    return ReportComponent(
        id=component_id,
        title=title,
        description=description,
        render=render,
        chrome=ComponentChrome.CARD,
        css=_CSS,
        js=BIO_TABLE_JS,
    )


FASTP_MULTI_COMPONENTS: Final[tuple[ReportComponent, ...]] = (
    _component(
        "bio.fastp_multi_overview",
        "Multi-sample fastp overview",
        "Reported before/after summary measurements across selected samples.",
        _table_renderer(
            "bio.fastp_multi_overview",
            "summary",
            lambda report: report.summary,
            multi_tables.overview_html,
        ),
    ),
    _component(
        "bio.fastp_multi_duplication",
        "Multi-sample fastp duplication",
        "Reported duplication percentages across selected samples.",
        _table_renderer(
            "bio.fastp_multi_duplication",
            "duplication",
            lambda report: report.duplication,
            multi_tables.duplication_html,
        ),
    ),
    _component(
        "bio.fastp_multi_adapter_cutting",
        "Multi-sample fastp adapter cutting",
        "Reported trimming totals, adapter sequences, and sequence counts.",
        render_adapter_cutting,
    ),
    _component(
        "bio.fastp_multi_filtering_result",
        "Multi-sample fastp filtering result",
        "Absolute reported filtering counts by sample and outcome.",
        render_filtering_result,
    ),
    _component(
        "bio.fastp_multi_insert_size",
        "Multi-sample fastp insert size",
        "Reported insert-size distributions, peaks, and unknown counts.",
        render_insert_size,
    ),
    _component(
        "bio.fastp_multi_quality_curves",
        "Multi-sample fastp quality curves",
        "Reported per-cycle mean and nucleotide quality comparisons.",
        _curve_renderer(content=False),
    ),
    _component(
        "bio.fastp_multi_content_curves",
        "Multi-sample fastp content curves",
        "Reported per-cycle nucleotide and GC percentage heatmaps.",
        _curve_renderer(content=True),
    ),
    _component(
        "bio.fastp_multi_read_statistics",
        "Multi-sample fastp read statistics",
        "Reported read counts, bases, quality-base counts, cycles, and availability.",
        render_read_statistics,
    ),
)
