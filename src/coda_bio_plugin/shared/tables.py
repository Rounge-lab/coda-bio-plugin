"""Complete bio tables rendered through workflow-coda's public API."""

from workflow_coda.context import RenderContext
from workflow_coda.core.table_parameters import TableValuePolicy
from workflow_coda.core.table_rendering import (
    TableColumn,
    TablePolicy,
)
from workflow_coda.core.table_rendering import (
    table_html as core_table_html,
)


def table_html(
    context: RenderContext,
    headers: tuple[str, ...],
    rows: tuple[tuple[str, ...], ...],
    *,
    artifact_type: str,
    max_visible_rows: int | None = None,
    copy_rows: str = "all",
    round_digits: int | None = None,
) -> str:
    """Render complete source rows with optional display rounding.

    ``artifact_type`` is retained for caller compatibility. Artifact
    resolution and parsing belong to the tool-specific adapter.
    """
    if not headers:
        return ""

    return core_table_html(
        context,
        tuple(TableColumn(label) for label in headers),
        rows,
        policy=TablePolicy(
            values=TableValuePolicy(
                round_digits=round_digits,
                # Preserve literal bio metadata tokens such as "None"
                # and "NA" until adapters explicitly choose otherwise.
                keep_default_na=False,
            ),
            max_visible_rows=max_visible_rows,
            copy_rows=copy_rows,
        ),
    )
