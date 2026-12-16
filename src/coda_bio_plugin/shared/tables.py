"""Tables using the installed workflow-coda core helpers.

This private integration must be tested when workflow-coda is upgraded.
"""

from workflow_coda.context import RenderContext
from workflow_coda.core.table import (
    _assemble_markup,
    _controls_bar,
    _RenderedTable,
    _sort_icons_html,
    _TableSpec,
)

from .numbers import format_table_value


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
    """Render complete rows with optional viewport and numeric formatting."""
    if not headers:
        return ""

    display_rows = (
        rows
        if round_digits is None
        else tuple(
            tuple(format_table_value(cell, round_digits) for cell in row)
            for row in rows
        )
    )
    rendered = _RenderedTable(labels=headers, rows=display_rows)
    spec = _TableSpec(
        artifact_type=artifact_type,
        sep="\t",
        header=True,
        columns=None,
        caption=None,
        column_widths=None,
        max_visible_rows=max_visible_rows,
        copy_rows=copy_rows,
    )
    return _assemble_markup(
        rendered,
        spec=spec,
        sort_icons=_sort_icons_html(context),
        controls_bar=_controls_bar(context),
        column_group="",
    )
