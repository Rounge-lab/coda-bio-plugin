"""QUAST parameter validation, artifact loading, and table outcomes."""

from workflow_coda.components import (
    ComponentParameters,
    PlacementInfo,
    RenderedComponent,
)
from workflow_coda.context import RenderContext
from workflow_coda.errors import ArtifactReadError, ArtifactUnavailableError

from ..shared.rendering import (
    caption_html,
    parse_parameters,
    parse_table_policy,
)
from .parser import (
    SUMMARY_FORMAT,
    SUMMARY_METRICS,
    QuastParseError,
    QuastReport,
    parse_quast,
)
from .tables import (
    RowSelector,
    report_table_html,
    selected_rows,
    summary_table_html,
)


def read_report(
    context: RenderContext,
    component_id: str,
    artifact_type: str,
    *,
    accepted_formats: frozenset[str],
) -> QuastReport:
    """Read one explicitly supplied artifact through the framework store."""
    artifact = context.store.require(artifact_type)
    declaration = artifact.declaration
    if declaration.format not in accepted_formats:
        expected = ", ".join(repr(name) for name in sorted(accepted_formats))
        raise ValueError(
            f"{component_id}: artifact {artifact_type!r} has format "
            f"{declaration.format!r}; expected one of: {expected}"
        )

    text = artifact.read_text()
    try:
        return parse_quast(text, format=declaration.format)
    except QuastParseError as exc:
        raise ArtifactReadError(
            f"{component_id}: artifact {declaration.id!r} "
            f"({artifact_type!r}) is not valid {declaration.format} data: {exc}"
        ) from exc


def render_report_table(
    context: RenderContext,
    parameters: ComponentParameters,
    *,
    component_id: str,
    accepted_formats: frozenset[str],
    selector: RowSelector,
    explanation: str,
) -> RenderedComponent:
    """Render available selected metrics without inventing missing values."""
    spec = parse_parameters(
        component_id,
        parameters,
        supports_table=False,
        extra_parameters=frozenset({"max_visible_rows", "copy_rows"}),
    )
    policy = parse_table_policy(component_id, parameters)
    try:
        report = read_report(
            context,
            component_id,
            spec.artifact_type,
            accepted_formats=accepted_formats,
        )
    except ArtifactUnavailableError as exc:
        return RenderedComponent.unavailable(str(exc))

    rows = selected_rows(report, selector)
    if not rows:
        return RenderedComponent.unavailable(
            f"{component_id}: artifact {spec.artifact_type!r} carries no "
            "metrics supported by this component"
        )

    # A reported row containing only '-' remains valid, visible data.
    table = report_table_html(context, report, rows, policy=policy)
    empty = (
        '<p class="coda-bio__empty">'
        "No numeric values were reported for the selected metrics."
        "</p>"
        if all(cell.unavailable for row in rows for cell in row.cells)
        else ""
    )
    return RenderedComponent.from_html(
        '<div class="coda-bio-quast">'
        f"{table}{empty}"
        f'<p class="coda-bio__explanation">{explanation} '
        "Percentage bars use a fixed 0–100 scale; other numeric bars use "
        "the largest available value in their column. Bars show magnitude, "
        "not a quality judgment. Compound counts remain literal text.</p>"
        f"{caption_html(spec.caption, namespace='coda-bio')}</div>"
    )


def render_reference_heatmap(
    context: RenderContext,
    _info: PlacementInfo,
    parameters: ComponentParameters,
) -> RenderedComponent:
    """Render one explicitly identified reference-summary matrix."""
    component_id = "bio.quast_reference_heatmap"
    spec = parse_parameters(
        component_id,
        parameters,
        supports_table=False,
        extra_parameters=frozenset({"metric", "max_visible_rows", "copy_rows"}),
    )
    policy = parse_table_policy(component_id, parameters)
    metric = parameters.get("metric")
    if not isinstance(metric, str) or metric not in SUMMARY_METRICS:
        raise ValueError(
            f"{component_id}: parameter 'metric' is required and must be one of: "
            + ", ".join(repr(name) for name in SUMMARY_METRICS)
        )

    try:
        artifact = context.store.require(spec.artifact_type)
        declaration = artifact.declaration
        if declaration.format != SUMMARY_FORMAT:
            raise ValueError(
                f"{component_id}: artifact {spec.artifact_type!r} has format "
                f"{declaration.format!r}; expected {SUMMARY_FORMAT!r}"
            )
        text = artifact.read_text()
    except ArtifactUnavailableError as exc:
        return RenderedComponent.unavailable(str(exc))

    try:
        report = parse_quast(text, format=SUMMARY_FORMAT, metric=metric)
    except QuastParseError as exc:
        raise ArtifactReadError(
            f"{component_id}: artifact {declaration.id!r} "
            f"({spec.artifact_type!r}) is not valid {SUMMARY_FORMAT} data: {exc}"
        ) from exc

    if not report.rows:
        return RenderedComponent.unavailable(
            f"{component_id}: artifact {spec.artifact_type!r} carries no reference rows"
        )

    labels = {
        "genome_fraction": "Genome fraction (%)",
        "nga50": "NGA50 (bp)",
        "misassemblies": "Misassembly events",
        "mismatches_per_100_kbp": "Mismatches per 100 kbp",
    }
    scale = (
        "Shading uses a fixed 0–100 percentage scale."
        if metric == "genome_fraction"
        else "Shading uses the largest available value across the entire matrix."
    )
    empty = (
        '<p class="coda-bio__empty">'
        "No numeric values were reported for this metric."
        "</p>"
        if all(cell.unavailable for row in report.rows for cell in row.cells)
        else ""
    )
    return RenderedComponent.from_html(
        '<div class="coda-bio-quast">'
        f"<p>{labels[metric]}</p>"
        f"{summary_table_html(context, report, policy=policy)}{empty}"
        f'<p class="coda-bio__explanation">{scale} '
        "Shading shows magnitude, not a quality judgment. A dash means "
        "unavailable, not zero. Reference labels and assembly membership "
        "are preserved as supplied; this component does not merge reports.</p>"
        f"{caption_html(spec.caption, namespace='coda-bio')}</div>"
    )
