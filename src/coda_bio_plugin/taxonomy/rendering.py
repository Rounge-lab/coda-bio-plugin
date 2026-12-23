"""Taxonomy artifact reading and escaped component markup."""

import html

from workflow_coda.context import RenderContext
from workflow_coda.errors import ArtifactReadError

from ..community.hierarchy import (
    HierarchyAbundance,
    ReconciliationPolicy,
    build_hierarchy,
)
from ..community.validation import CommunityValidationError
from ..shared.rendering import RenderSpec
from ..shared.rendering import caption_html as shared_caption_html
from .abundance_parser import (
    FORMAT as ABUNDANCE_FORMAT,
)
from .abundance_parser import (
    TaxonomyAbundanceParseError,
    parse_taxonomy_abundance,
)
from .nodes_parser import (
    FORMAT as NODES_FORMAT,
)
from .nodes_parser import (
    TaxonomyNodesParseError,
    parse_taxonomy_nodes,
)


def paragraph(text: str) -> str:
    """Render supporting annotations in the shared muted style."""
    return f'<p class="coda-bio__explanation">{html.escape(text)}</p>'


def caption_html(caption: str | None) -> str:
    return shared_caption_html(caption, namespace="coda-bio")


def read_report(
    context: RenderContext,
    component_id: str,
    spec: RenderSpec,
) -> HierarchyAbundance:
    """Read an explicitly declared format and reconcile its observations."""
    artifact = context.store.require(spec.artifact_type)
    declaration = artifact.declaration
    format_name = declaration.format

    if format_name not in (ABUNDANCE_FORMAT, NODES_FORMAT):
        raise ValueError(
            f"{component_id}: artifact {spec.artifact_type!r} has "
            f"format {format_name!r}; expected {ABUNDANCE_FORMAT!r} "
            f"or {NODES_FORMAT!r}"
        )

    text = artifact.read_text()
    try:
        if format_name == ABUNDANCE_FORMAT:
            profile = parse_taxonomy_abundance(text)
            policy = ReconciliationPolicy(
                absent_direct_is_zero=True,
                tolerance=0.0,
            )
        else:
            profile = parse_taxonomy_nodes(text)
            policy = ReconciliationPolicy(
                absent_direct_is_zero=False,
                tolerance=0.0,
            )

        return build_hierarchy(profile, policy=policy)
    except (
        TaxonomyAbundanceParseError,
        TaxonomyNodesParseError,
        CommunityValidationError,
    ) as exc:
        raise ArtifactReadError(
            f"{component_id}: artifact {declaration.id!r} "
            f"({spec.artifact_type!r}) is not valid "
            f"{format_name} data: {exc}"
        ) from exc


def profile_scope_html(report: HierarchyAbundance) -> str:
    """Describe the supplied composition without implying normalization."""
    profile = report.profile
    return paragraph(
        f"Units: {profile.units}. "
        f"Denominator: {profile.denominator}. "
        f"Profile coverage: {profile.completeness}. "
        "Abundances are not rescaled. Profile coverage does not imply "
        "complete taxonomic assignment."
    )


def reconciliation_html(report: HierarchyAbundance) -> str:
    """Explain accepted reconciliation adjustments in component content."""
    return "".join(paragraph(note) for note in report.notes)
