"""GenBank overview, feature table, and linear genome components."""

import html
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
from .figures import build_circular_annotation, build_linear_annotation
from .grouping import ordered_groups
from .layout import build_linear_layout
from .model import AnnotationCollection
from .parameters import parse_annotation_parameters, select_records
from .rendering import paragraph, read_collection, wrap
from .tables import (
    RNA_TYPES,
    feature_table_html,
    overview_details_html,
    overview_table_html,
)


def _stats(collection: AnnotationCollection) -> str:
    counts = [record.feature_counts for record in collection.records]
    items = (
        ("Records", len(collection.records)),
        ("Total length (bp)", sum(record.length for record in collection.records)),
        ("CDS features", sum(count["CDS"] for count in counts)),
        (
            "RNA features",
            sum(count[name] for count in counts for name in RNA_TYPES),
        ),
    )
    return (
        '<dl class="coda-bio__stats">'
        + "".join(
            '<div class="coda-bio__stat">'
            f'<dt class="coda-bio__stat-title">{html.escape(label)}</dt>'
            f'<dd class="coda-bio__stat-value">{value}</dd>'
            "</div>"
            for label, value in items
        )
        + "</dl>"
    )


def render_overview(
    context: RenderContext,
    _info: PlacementInfo,
    parameters: ComponentParameters,
) -> RenderedComponent:
    component_id = "bio.annotation_overview"
    spec = parse_annotation_parameters(component_id, parameters, view="overview")
    try:
        collection = read_collection(context, component_id, spec)
    except ArtifactUnavailableError as exc:
        return RenderedComponent.unavailable(str(exc))

    body = (
        _stats(collection)
        + overview_table_html(context, collection, spec.policy)
        + paragraph(
            "Counts represent source features, not unique genes or location "
            "parts. Other features exclude source, CDS, tRNA, and rRNA. "
            "RNA totals include tRNA, rRNA, ncRNA, and tmRNA. "
            "Total length sums all records without deduplication."
        )
        + overview_details_html(context, collection, spec.policy)
    )
    if not any(
        feature.type != "source"
        for record in collection.records
        for feature in record.features
    ):
        body += paragraph("No non-source annotations were reported.", empty=True)
    return RenderedComponent.from_html(wrap(body, spec))


def render_table(
    context: RenderContext,
    _info: PlacementInfo,
    parameters: ComponentParameters,
) -> RenderedComponent:
    component_id = "bio.annotation_table"
    spec = parse_annotation_parameters(component_id, parameters, view="table")
    try:
        collection = read_collection(context, component_id, spec)
    except ArtifactUnavailableError as exc:
        return RenderedComponent.unavailable(str(exc))

    records = select_records(
        collection,
        spec.record_id,
        component_id=component_id,
        require_single=False,
    )
    body = feature_table_html(context, records, spec.policy)
    body += paragraph(
        "Each row represents one source feature. Qualifier summaries use "
        "JSON arrays to preserve multiple and empty values. Complete values "
        "are retained in the disclosure. Locations use one-based notation."
    )
    if not any(record.features for record in records):
        body += paragraph("No features were reported.", empty=True)
    return RenderedComponent.from_html(wrap(body, spec))


def render_genome(
    context: RenderContext,
    _info: PlacementInfo,
    parameters: ComponentParameters,
) -> RenderedComponent:
    component_id = "bio.genome_annotation"
    spec = parse_annotation_parameters(component_id, parameters, view="plot")
    try:
        collection = read_collection(context, component_id, spec)
    except ArtifactUnavailableError as exc:
        return RenderedComponent.unavailable(str(exc))

    record = select_records(
        collection,
        spec.record_id,
        component_id=component_id,
        require_single=True,
    )[0]
    selected = tuple(
        feature for feature in record.features if feature.type in spec.feature_types
    )
    layout = build_linear_layout(selected)
    body = paragraph(
        f"Record {record.id}: {record.length} bp; reported topology: "
        f"{record.topology}. Selected {len(selected)} of "
        f"{len(record.features)} source features; "
        f"{len(layout.features)} have drawable local intervals."
    )
    if layout.remote_parts or layout.unknown_parts or layout.between_base_parts:
        body += paragraph(
            "Parts not drawn: "
            f"{layout.remote_parts} remote, "
            f"{layout.unknown_parts} with unknown endpoints, "
            f"{layout.between_base_parts} between-base sites. "
            "These annotations remain available in bio.annotation_table."
        )

    groups = ordered_groups(selected, spec.group_by)
    if (
        selected
        and spec.group_by.startswith("qualifier:")
        and all(group.missing for group in groups)
    ):
        body += paragraph(
            f"No selected features supply qualifier "
            f"{spec.group_by.removeprefix('qualifier:')!r}; "
            "all use the Not supplied group."
        )
    category_count = sum(not group.missing for group in groups)
    palette_length = (
        min(len(context.theme.light.series), len(context.theme.dark.series))
        if layout.features
        else 0
    )
    if palette_length and category_count > palette_length:
        body += paragraph(
            f"{category_count} categories exceed the {palette_length}-color "
            "palette; some categories share colors."
        )

    if not layout.features:
        body += paragraph(
            "No selected features have drawable local intervals.",
            empty=True,
        )
        return RenderedComponent.from_html(wrap(body, spec))

    if spec.layout == "circular":
        body += paragraph(
            "Circular presentation places the origin at twelve o'clock, "
            "with genomic coordinates increasing clockwise. Forward arrows "
            "point clockwise and reverse arrows counterclockwise. "
            "Concentric lanes follow the existing strand-band ordering; "
            "they are not separate biological molecules. "
            "Nearby coordinate labels around the origin are suppressed."
        )
        if record.topology != "circular":
            body += paragraph(
                f"This record's reported topology is {record.topology!r}. "
                "Circular presentation does not establish circular topology."
            )
        builder = build_circular_annotation
    else:
        body += paragraph(
            "This is a linear presentation. Origin-spanning compound parts "
            "remain at opposite ends of the axis. Use the horizontal range "
            "slider to select a genomic interval."
        )
        builder = build_linear_annotation

    body += paragraph(
        "Arrows indicate reported strand direction. Unknown or mixed strands "
        "are nondirectional. Compound parts share a lane and remain separate; "
        "only the terminal part receives an arrowhead. Fuzzy endpoints use "
        "nominal coordinates. Joined and ordered parts have no connecting "
        "line. Labels appear where the initial-view fit estimate permits; "
        "complete names remain available in hover."
    )
    figure, description, binding = builder(
        context.theme,
        record,
        selected,
        layout,
        group_by=spec.group_by,
        tick_step=spec.tick_step,
    )
    result = RenderedComponent.from_figure(
        figure, description=description, theme=binding
    )
    assert result.html is not None
    return replace(result, html=wrap(result.html + body, spec))


ANNOTATION_COMPONENTS: Final[tuple[ReportComponent, ...]] = (
    ReportComponent(
        id="bio.annotation_overview",
        title="Annotation record overview",
        description="GenBank records, lengths, topology, and annotation counts.",
        render=render_overview,
        chrome=ComponentChrome.CARD,
        css=BIO_TABLE_CSS,
        js=BIO_TABLE_JS,
    ),
    ReportComponent(
        id="bio.annotation_table",
        title="Reported genome annotations",
        description="Complete GenBank feature rows and qualifier values.",
        render=render_table,
        chrome=ComponentChrome.CARD,
        css=BIO_TABLE_CSS,
        js=BIO_TABLE_JS,
    ),
    ReportComponent(
        id="bio.genome_annotation",
        title="Genome annotation",
        description=(
            "Linear or circular genome annotations with reported strand direction."
        ),
        render=render_genome,
        chrome=ComponentChrome.CARD,
        css=BIO_CSS,
    ),
)
