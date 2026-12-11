"""QUAST assembly, contiguity, alignment, and error table components."""

import re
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
from .rendering import render_reference_heatmap, render_report_table

_MAIN: Final[frozenset[str]] = frozenset({"bio.quast_report"})
_MISASSEMBLIES: Final[frozenset[str]] = _MAIN | {"bio.quast_misassemblies_report"}
_UNALIGNED: Final[frozenset[str]] = _MAIN | {"bio.quast_unaligned_report"}
_CONTIGUITY: Final[re.Pattern[str]] = re.compile(r"(?:N|NG|NA|NGA|L|LG|LA|LGA)[0-9]+")
QUAST_TABLE_CSS: Final[str] = (
    BIO_TABLE_CSS
    + "\n"
    + load_css(
        "coda_bio_plugin",
        "assets/quast.css",
        distribution="coda-bio-plugin",
    )
)

_ALIGNMENT_METRICS: Final[frozenset[str]] = frozenset(
    {
        "Reference length",
        "Reference GC (%)",
        "Genome fraction (%)",
        "Duplication ratio",
        "Largest alignment",
        "Total aligned length",
    }
)
_MISASSEMBLY_METRICS: Final[frozenset[str]] = frozenset(
    {
        "# misassemblies",
        "# contig misassemblies",
        "# c. relocations",
        "# c. translocations",
        "# c. inversions",
        "# c. interspecies translocations",
        "# scaffold misassemblies",
        "# s. relocations",
        "# s. translocations",
        "# s. inversions",
        "# s. interspecies translocations",
        "# misassembled contigs",
        "Misassembled contigs length",
        "# possibly misassembled contigs",
        "# possible misassemblies",
        "# local misassemblies",
        "# scaffold gap ext. mis.",
        "# scaffold gap loc. mis.",
        "# unaligned mis. contigs",
    }
)
_UNALIGNED_METRICS: Final[frozenset[str]] = frozenset(
    {
        "# unaligned contigs",
        "Unaligned length",
        "# fully unaligned contigs",
        "Fully unaligned length",
        "# partially unaligned contigs",
        "Partially unaligned length",
        "# N's",
    }
)
_MISMATCH_METRICS: Final[frozenset[str]] = frozenset(
    {
        "# mismatches",
        "# mismatches per 100 kbp",
        "# indels",
        "# indels per 100 kbp",
        "# indels (<= 5 bp)",
        "# indels (> 5 bp)",
        "Indels length",
        "# N's per 100 kbp",
    }
)

_MISSINGNESS: Final[str] = (
    "A dash means the producer reported an unavailable value, not zero. "
    "Metrics absent from this artifact are not synthesized."
)


def _assembly_metric(label: str) -> bool:
    return (
        label in {"# contigs", "Largest contig", "Total length", "GC (%)"}
        or label.startswith("# contigs (>= ")
        or label.startswith("Total length (>= ")
    )


def _contiguity_metric(label: str) -> bool:
    return _CONTIGUITY.fullmatch(label) is not None or label in {
        "auN",
        "auNG",
        "auNA",
        "auNGA",
    }


def render_assembly_statistics(
    context: RenderContext,
    _info: PlacementInfo,
    parameters: ComponentParameters,
) -> RenderedComponent:
    return render_report_table(
        context,
        parameters,
        component_id="bio.quast_assembly_statistics",
        accepted_formats=_MAIN,
        selector=_assembly_metric,
        explanation=(
            "Counts and lengths retain the producer's reported contig thresholds. "
            + _MISSINGNESS
        ),
    )


def render_contiguity(
    context: RenderContext,
    _info: PlacementInfo,
    parameters: ComponentParameters,
) -> RenderedComponent:
    return render_report_table(
        context,
        parameters,
        component_id="bio.quast_contiguity",
        accepted_formats=_MAIN,
        selector=_contiguity_metric,
        explanation=(
            "N, NG, NA, and NGA metrics retain their distinct producer-reported "
            "denominators and alignment scopes. These summary metrics do not "
            "reconstruct complete contiguity curves. " + _MISSINGNESS
        ),
    )


def render_alignment(
    context: RenderContext,
    _info: PlacementInfo,
    parameters: ComponentParameters,
) -> RenderedComponent:
    return render_report_table(
        context,
        parameters,
        component_id="bio.quast_alignment",
        accepted_formats=_MAIN,
        selector=lambda label: label in _ALIGNMENT_METRICS,
        explanation=(
            "Reference measurements describe this artifact's evaluation scope. "
            "Genome fraction is reported as a percentage. " + _MISSINGNESS
        ),
    )


def render_misassemblies(
    context: RenderContext,
    _info: PlacementInfo,
    parameters: ComponentParameters,
) -> RenderedComponent:
    return render_report_table(
        context,
        parameters,
        component_id="bio.quast_misassemblies",
        accepted_formats=_MISASSEMBLIES,
        selector=lambda label: label in _MISASSEMBLY_METRICS,
        explanation=(
            "Misassembly events, affected contigs, and affected lengths are "
            "distinct measurements. Detailed breakdowns appear only when "
            "reported in the supplied artifact. " + _MISSINGNESS
        ),
    )


def render_unaligned(
    context: RenderContext,
    _info: PlacementInfo,
    parameters: ComponentParameters,
) -> RenderedComponent:
    return render_report_table(
        context,
        parameters,
        component_id="bio.quast_unaligned",
        accepted_formats=_UNALIGNED,
        selector=lambda label: label in _UNALIGNED_METRICS,
        explanation=(
            "Compound counts such as '933 + 18 part' report fully unaligned "
            "contigs followed by partially unaligned contigs. They are not "
            "collapsed into a single count. " + _MISSINGNESS
        ),
    )


def render_mismatches(
    context: RenderContext,
    _info: PlacementInfo,
    parameters: ComponentParameters,
) -> RenderedComponent:
    return render_report_table(
        context,
        parameters,
        component_id="bio.quast_mismatches",
        accepted_formats=_MISASSEMBLIES,
        selector=lambda label: label in _MISMATCH_METRICS,
        explanation=(
            "Absolute counts, indel lengths, and rates per 100 kbp retain "
            "their producer-reported units. Rates are not recalculated. " + _MISSINGNESS
        ),
    )


QUAST_COMPONENTS: Final[tuple[ReportComponent, ...]] = (
    ReportComponent(
        id="bio.quast_assembly_statistics",
        title="QUAST assembly statistics",
        description="Reported assembly sizes, contig counts, and GC percentages.",
        render=render_assembly_statistics,
        chrome=ComponentChrome.CARD,
        css=QUAST_TABLE_CSS,
        js=BIO_TABLE_JS,
    ),
    ReportComponent(
        id="bio.quast_contiguity",
        title="QUAST contiguity",
        description="Reported contiguity summary metrics.",
        render=render_contiguity,
        chrome=ComponentChrome.CARD,
        css=QUAST_TABLE_CSS,
        js=BIO_TABLE_JS,
    ),
    ReportComponent(
        id="bio.quast_alignment",
        title="QUAST alignment",
        description="Reported reference coverage and alignment measurements.",
        render=render_alignment,
        chrome=ComponentChrome.CARD,
        css=QUAST_TABLE_CSS,
        js=BIO_TABLE_JS,
    ),
    ReportComponent(
        id="bio.quast_misassemblies",
        title="QUAST misassemblies",
        description="Reported misassembly counts, lengths, and breakdowns.",
        render=render_misassemblies,
        chrome=ComponentChrome.CARD,
        css=QUAST_TABLE_CSS,
        js=BIO_TABLE_JS,
    ),
    ReportComponent(
        id="bio.quast_unaligned",
        title="QUAST unaligned contigs",
        description="Reported fully and partially unaligned measurements.",
        render=render_unaligned,
        chrome=ComponentChrome.CARD,
        css=QUAST_TABLE_CSS,
        js=BIO_TABLE_JS,
    ),
    ReportComponent(
        id="bio.quast_mismatches",
        title="QUAST mismatches and indels",
        description="Reported mismatch and indel counts, lengths, and rates.",
        render=render_mismatches,
        chrome=ComponentChrome.CARD,
        css=QUAST_TABLE_CSS,
        js=BIO_TABLE_JS,
    ),
    ReportComponent(
        id="bio.quast_reference_heatmap",
        title="QUAST reference heatmap",
        description="An explicitly identified reference-by-assembly summary matrix.",
        render=render_reference_heatmap,
        chrome=ComponentChrome.CARD,
        css=QUAST_TABLE_CSS,
        js=BIO_TABLE_JS,
    ),
)
