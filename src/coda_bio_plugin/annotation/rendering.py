"""Artifact loading and escaped annotation component markup."""

import html

from workflow_coda.context import RenderContext
from workflow_coda.errors import ArtifactReadError

from ..shared.rendering import caption_html
from .genbank_parser import FORMAT, parse_genbank
from .model import AnnotationCollection
from .parameters import AnnotationSpec
from .validation import GenbankParseError


def read_collection(
    context: RenderContext,
    component_id: str,
    spec: AnnotationSpec,
) -> AnnotationCollection:
    """Load the declared format and preserve parser failures as read errors."""
    artifact = context.store.require(spec.common.artifact_type)
    declaration = artifact.declaration
    if declaration.format != FORMAT:
        raise ValueError(
            f"{component_id}: artifact {spec.common.artifact_type!r} has "
            f"format {declaration.format!r}; expected {FORMAT!r}"
        )

    text = artifact.read_text()
    try:
        return parse_genbank(text)
    except GenbankParseError as exc:
        raise ArtifactReadError(
            f"{component_id}: artifact {declaration.id!r} "
            f"({spec.common.artifact_type!r}) is not valid {FORMAT}: {exc}"
        ) from exc


def paragraph(text: str, *, empty: bool = False) -> str:
    """Render escaped explanation or empty-state text."""
    css_class = "coda-bio__empty" if empty else "coda-bio__explanation"
    return f'<p class="{css_class}">{html.escape(text)}</p>'


def wrap(body: str, spec: AnnotationSpec) -> str:
    """Wrap trusted rendered markup and an escaped caption."""
    return (
        '<div class="coda-bio coda-bio-annotation">'
        + body
        + caption_html(spec.common.caption, namespace="coda-bio")
        + "</div>"
    )
