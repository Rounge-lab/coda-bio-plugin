"""Packaged assets and version-coupled core-table integration."""

from importlib import resources

from workflow_coda.core.plugin import get_plugin as get_core_plugin
from workflow_coda.errors import PluginAssetError


def load_css(package: str, path: str, *, distribution: str) -> str:
    """Read packaged UTF-8 CSS with an actionable installation error."""
    try:
        return resources.files(package).joinpath(path).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise PluginAssetError(
            f"{distribution} asset {path!r} is missing or unreadable "
            f"- reinstall {distribution}"
        ) from exc


def core_table_assets() -> tuple[str, str]:
    """Return core.table's assets through the public plugin roster."""
    table = next(
        (
            component
            for component in get_core_plugin().components
            if component.id == "core.table"
        ),
        None,
    )
    if table is None or table.css is None or table.js is None:
        raise PluginAssetError(
            "workflow-coda core.table must declare CSS and JavaScript "
            "for coda-bio-plugin table integration"
        )
    return table.css, table.js


def guard_core_table_js(core_js: str) -> str:
    """Activate enhancements; core guards each table's initialization.

    Multiple bio and core contributions may include the same script.
    Core's per-table marker prevents repeated listener registration.
    """
    return f'document.documentElement.classList.add("coda-js");\n{core_js}'
