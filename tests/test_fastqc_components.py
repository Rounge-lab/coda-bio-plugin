"""FastQC components exercised through their registered roster and real stores."""

import json
import sys
from importlib import resources
from pathlib import Path
from typing import Any

import pytest
from workflow_coda.artifact_store import ArtifactStore
from workflow_coda.components import ComponentChrome, ComponentStatus, PlacementInfo
from workflow_coda.context import RenderContext
from workflow_coda.core.plugin import _TABLE
from workflow_coda.errors import ArtifactReadError
from workflow_coda.icons import IconLibrary, IconSource
from workflow_coda.manifest import MANIFEST_SCHEMA_VERSION

from coda_bio_plugin.fastqc.components import (
    FASTQC_COMPONENTS,
    FASTQC_CSS,
    FASTQC_TABLE_CSS,
    FASTQC_TABLE_JS,
)
from coda_bio_plugin.fastqc.parser import MODULE_NAMES
from coda_bio_plugin.fastqc.rendering import disclosure_summary_html
from coda_bio_plugin.plugin import get_plugin

TYPE = "org.example.fastqc"
EXAMPLE = Path("docs/examples/fastqc/fastqc_data.txt")
DATA_TABLE_TITLE = '<span class="coda-bio-fastqc__disclosure-title">Data table</span>'
ADDITIONAL_MODULES_TITLE = (
    '<span class="coda-bio-fastqc__disclosure-title">Additional modules</span>'
)
NON_CHART_COMPONENTS = {
    "bio.fastqc_overview",
    "bio.fastqc_basic_statistics",
    "bio.fastqc_overrepresented_sequences",
}


def context(
    tmp_path: Path,
    text: str,
    *,
    fmt: str = "bio.fastqc",
    status: str = "complete",
    icons: bool = True,
) -> RenderContext:
    (tmp_path / "fastqc.txt").write_text(text, encoding="utf-8")
    manifest = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "producer": {"name": "fixture", "version": "1"},
        "dimensions": {},
        "artifacts": [
            {
                "id": "fastqc",
                "type": TYPE,
                "schema_version": "1.0",
                "path": "fastqc.txt",
                "format": fmt,
                "status": status,
            }
        ],
    }
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    sources = (IconSource.for_plugin("core", "workflow_coda.core"),) if icons else ()
    return RenderContext(
        store=ArtifactStore.from_manifest_file(path),
        icons=IconLibrary(sources),
    )


def component(id_: str) -> Any:
    return next(item for item in get_plugin().components if item.id == id_)


def render(ctx: RenderContext, id_: str, parameters: dict[str, Any]) -> Any:
    return component(id_).render(ctx, PlacementInfo(title="Ignored"), parameters)


def test_registration() -> None:
    first = get_plugin()
    second = get_plugin()
    assert first is not second

    single_ids = {item.id for item in FASTQC_COMPONENTS}
    fastqc = tuple(item for item in first.components if item.id in single_ids)
    assert fastqc == FASTQC_COMPONENTS
    assert len(fastqc) == 11
    assert fastqc[0].id == "bio.fastqc_overview"
    assert [item.title for item in fastqc[1:]] == list(MODULE_NAMES)
    assert all(item.chrome is ComponentChrome.CARD for item in fastqc)

    markdown_css = (
        resources.files("workflow_coda.core")
        .joinpath("assets", "markdown.css")
        .read_text(encoding="utf-8")
    )
    assert fastqc[0].css == f"{FASTQC_CSS}\n{markdown_css}"
    assert fastqc[0].js is None
    assert all(item.css == FASTQC_TABLE_CSS for item in fastqc[1:])

    assert _TABLE.css is not None
    assert all(
        item.css is not None and item.css.endswith(_TABLE.css) for item in fastqc[1:]
    )

    assert all(item.js == FASTQC_TABLE_JS for item in fastqc[1:])
    assert _TABLE.js is not None
    assert all(item.js is not None and _TABLE.js in item.js for item in fastqc[1:])

    assert "document.currentScript" not in FASTQC_TABLE_JS
    assert "data-coda-bio-table-initialized" not in FASTQC_TABLE_JS
    assert 'root.getAttribute("data-coda-table-enhanced")' in FASTQC_TABLE_JS
    assert 'document.documentElement.classList.add("coda-js")' in FASTQC_TABLE_JS
    assert "bio.fastqc" in [item.format for item in first.artifact_verifiers]
    assert first.metadata.icons_package is None


@pytest.mark.parametrize("item", FASTQC_COMPONENTS, ids=lambda item: item.id)
def test_every_registered_component_renders_by_default(
    tmp_path: Path, item: Any
) -> None:
    ctx = context(tmp_path, EXAMPLE.read_text(encoding="utf-8"))
    result = item.render(ctx, PlacementInfo(title="Ignored"), {"artifact": TYPE})

    assert result.status is ComponentStatus.OK
    assert result.html is not None
    assert "Ignored" not in result.html
    assert DATA_TABLE_TITLE not in result.html

    if item.id == "bio.fastqc_basic_statistics":
        assert "<table" in result.html
        assert "VC1_1.fastq.gz" in result.html
        assert 'class="coda-table__controls"' in result.html
        assert "coda-table__sort-icon" in result.html
        assert 'data-key="Measure"' in result.html
        assert 'data-type="text"' in result.html
        assert 'data-key="Value"' in result.html
    else:
        assert "<table" not in result.html

    if item.id not in NON_CHART_COMPONENTS:
        assert 'class="coda-figure"' in result.html
        assert 'aria-label="' in result.html
        assert result.html.count('data-coda-figure-theme="') == 1
    else:
        assert "data-coda-figure-theme" not in result.html


@pytest.mark.parametrize(
    ("id_", "text"),
    [
        (
            "bio.fastqc_per_base_n_content",
            "##FastQC\t1\n"
            ">>Per base N content\tpass\n"
            "#Base\tN-Count\n"
            "1\t0\n"
            ">>END_MODULE\n",
        ),
        (
            "bio.fastqc_overrepresented_sequences",
            "##FastQC\t1\n"
            ">>Overrepresented sequences\tpass\n"
            "#Sequence\tCount\tPercentage\tPossible Source\n"
            "ACGT\t3\t1.5\tadapter\n"
            ">>END_MODULE\n",
        ),
    ],
)
@pytest.mark.parametrize("include_table", [False, True], ids=["disabled", "enabled"])
def test_optional_table_for_chart_and_table_components(
    tmp_path: Path,
    id_: str,
    text: str,
    include_table: bool,
) -> None:
    ctx = context(tmp_path, text)
    parameters: dict[str, Any] = {"artifact": TYPE}
    if include_table:
        parameters["include_table"] = True
    outcome = render(ctx, id_, parameters)

    assert outcome.status is ComponentStatus.OK
    assert outcome.html is not None
    if id_ == "bio.fastqc_per_base_n_content":
        assert 'class="coda-figure"' in outcome.html
        assert outcome.html.count('data-coda-figure-theme="') == 1
    if include_table:
        if id_ == "bio.fastqc_per_base_n_content":
            assert DATA_TABLE_TITLE in outcome.html
        assert "<table" in outcome.html
        assert 'class="coda-table__controls"' in outcome.html
        assert "coda-table__sort-icon" in outcome.html
        assert (
            'data-key="Base"' in outcome.html or 'data-key="Sequence"' in outcome.html
        )
        assert 'data-type="numeric"' in outcome.html
        assert "ACGT" in outcome.html or id_ != "bio.fastqc_overrepresented_sequences"
    else:
        assert "<table" not in outcome.html
        assert DATA_TABLE_TITLE not in outcome.html
        assert 'class="coda-table__controls"' not in outcome.html
        assert "coda-table__sort-icon" not in outcome.html
        assert "ACGT" not in outcome.html


@pytest.mark.parametrize(
    "parameters",
    [
        {},
        {"artifact": None},
        {"artifact": 3},
        {"artifact": "  "},
        {"artifact": TYPE, "caption": None},
        {"artifact": TYPE, "caption": 3},
        {"artifact": TYPE, "caption": "  "},
        {"artifact": TYPE, "artifct": "x"},
        {"artifact": TYPE, "title": "misplaced"},
        {"artifact": TYPE, "include_table": None},
        {"artifact": TYPE, "include_table": "true"},
        {"artifact": TYPE, "include_table": 1},
    ],
)
def test_parameter_errors_precede_store_access(
    tmp_path: Path, parameters: dict[str, Any]
) -> None:
    ctx = context(tmp_path, "not FastQC", status="failed")
    with pytest.raises(ValueError, match="bio.fastqc_overrepresented_sequences"):
        render(ctx, "bio.fastqc_overrepresented_sequences", parameters)


def test_basic_statistics_rejects_include_table_before_store_access(
    tmp_path: Path,
) -> None:
    ctx = context(tmp_path, "not FastQC", status="failed")
    with pytest.raises(ValueError, match="bio.fastqc_basic_statistics"):
        render(
            ctx,
            "bio.fastqc_basic_statistics",
            {"artifact": TYPE, "include_table": False},
        )


def test_overview_rejects_include_table_before_store_access(tmp_path: Path) -> None:
    ctx = context(tmp_path, "not FastQC", status="failed")
    with pytest.raises(ValueError, match="bio.fastqc_overview"):
        render(ctx, "bio.fastqc_overview", {"artifact": TYPE, "include_table": True})


@pytest.mark.parametrize(
    ("body", "include_table", "has_header", "has_metadata"),
    [
        ("", False, False, False),
        ("", True, False, False),
        ("#Base\tN-Count\n", False, True, False),
        ("#Base\tN-Count\n", True, True, False),
        (
            "#Total Deduplicated Percentage\t62.5\n",
            False,
            False,
            True,
        ),
        (
            "#Total Deduplicated Percentage\t62.5\n"
            "#Duplication Level\tPercentage of deduplicated\tPercentage of total\n",
            True,
            True,
            True,
        ),
    ],
)
def test_empty_modules_table_options_and_no_plotly_import(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    body: str,
    include_table: bool,
    has_header: bool,
    has_metadata: bool,
) -> None:
    if has_metadata:
        module_name = "Sequence Duplication Levels"
        component_id = "bio.fastqc_sequence_duplication_levels"
    else:
        module_name = "Per base N content"
        component_id = "bio.fastqc_per_base_n_content"
    text = f"##FastQC\t1\n>>{module_name}\twarn\n{body}>>END_MODULE\n"
    ctx = context(tmp_path, text)
    monkeypatch.setitem(sys.modules, "plotly", None)
    parameters: dict[str, Any] = {"artifact": TYPE}
    if include_table:
        parameters["include_table"] = True

    outcome = render(ctx, component_id, parameters)

    assert outcome.status is ComponentStatus.OK
    assert outcome.html is not None
    assert "Warn" in outcome.html
    assert "border-left-color: var(--coda-warning);" in outcome.html
    assert "This module contains no data rows." in outcome.html
    assert ("<table" in outcome.html) is (include_table and has_header)
    assert ("Total Deduplicated Percentage" in outcome.html) is has_metadata
    assert ("<th scope=" in outcome.html) is (include_table and has_header)
    assert 'class="coda-figure"' not in outcome.html
    assert "data-coda-figure-theme" not in outcome.html
    if include_table and has_header:
        assert 'class="coda-table__controls"' in outcome.html
        assert "coda-table__sort-icon" in outcome.html
        assert 'data-type="text"' in outcome.html


@pytest.mark.parametrize(
    ("body", "has_table_header"),
    [
        ("#Measure\tValue\n", True),
        ("", False),
    ],
)
def test_basic_statistics_always_shows_empty_notice_and_available_header(
    tmp_path: Path,
    body: str,
    has_table_header: bool,
) -> None:
    text = f"##FastQC\t1\n>>Basic Statistics\twarn\n{body}>>END_MODULE\n"
    ctx = context(tmp_path, text)
    outcome = render(ctx, "bio.fastqc_basic_statistics", {"artifact": TYPE})

    assert outcome.status is ComponentStatus.OK
    assert outcome.html is not None
    assert "This module contains no data rows." in outcome.html
    assert ("<table" in outcome.html) is has_table_header
    assert ("<th scope=" in outcome.html) is has_table_header
    if has_table_header:
        assert "Measure" in outcome.html
        assert "Value" in outcome.html
        assert 'class="coda-table__controls"' in outcome.html
        assert "coda-table__sort-icon" in outcome.html
        assert 'data-key="Measure"' in outcome.html
        assert 'data-key="Value"' in outcome.html


def test_format_and_parse_failures(tmp_path: Path) -> None:
    ctx = context(tmp_path, "bad", fmt="txt")
    with pytest.raises(ValueError, match="expected 'bio.fastqc'"):
        render(ctx, "bio.fastqc_basic_statistics", {"artifact": TYPE})

    ctx = context(tmp_path, "bad")
    with pytest.raises(ArtifactReadError, match="fastqc") as caught:
        render(ctx, "bio.fastqc_basic_statistics", {"artifact": TYPE})
    assert caught.value.__cause__ is not None


def test_unavailable_and_missing_modules(tmp_path: Path) -> None:
    ctx = context(tmp_path, "bad", status="failed", icons=False)
    outcome = render(ctx, "bio.fastqc_overview", {"artifact": TYPE})
    assert outcome.status is ComponentStatus.UNAVAILABLE

    ctx = context(tmp_path, "##FastQC\t1\n")
    outcome = render(ctx, "bio.fastqc_basic_statistics", {"artifact": TYPE})
    assert outcome.status is ComponentStatus.UNAVAILABLE
    assert outcome.message is not None
    assert "carries no module 'Basic Statistics'" in outcome.message

    outcome = render(ctx, "bio.fastqc_overview", {"artifact": "org.example.absent"})
    assert outcome.status is ComponentStatus.UNAVAILABLE


def test_overview_counts_order_and_additional_modules(tmp_path: Path) -> None:
    text = (
        "##FastQC\t1<&\n"
        ">>Basic Statistics\tpass\n>>END_MODULE\n"
        ">>Per base N content\twarn\n>>END_MODULE\n"
        ">>Adapter Content\tfail\n>>END_MODULE\n"
        ">>Extra <module>\twarn\nopaque\n>>END_MODULE\n"
    )
    ctx = context(tmp_path, text)
    outcome = render(ctx, "bio.fastqc_overview", {"artifact": TYPE})

    assert outcome.status is ComponentStatus.OK
    assert outcome.html is not None
    page = outcome.html
    assert "1&lt;&amp;" in page
    assert '<div class="coda-prose"><div><hr></div></div>' in page

    start = page.index(
        '<ul class="coda-bio-fastqc__counts" '
        'aria-label="Standard module status counts">'
    )
    end = page.index("</ul>", start)
    counts = page[start:end]
    expected = (
        ">1</span> Pass",
        ">1</span> Warn",
        ">1</span> Fail",
        ">7</span> Unavailable",
    )
    positions = [counts.index(label) for label in expected]
    assert positions == sorted(positions)

    # Three reported-status icons plus the additional-modules dropdown.
    assert page.count('class="coda-icon"') == 4
    assert page.index("Basic Statistics") < page.index("Per base sequence quality")
    assert page.index("Per base N content") < page.index("Adapter Content")
    assert ADDITIONAL_MODULES_TITLE in page
    assert (
        '<span class="coda-bio-fastqc__dropdown">'
        f"{ctx.icons.load('core-dropdown').markup}</span>"
    ) in page
    assert "Extra &lt;module&gt;: Warn" in page
    for icon in ("core-check", "core-info", "core-warning"):
        assert ctx.icons.load(icon).markup in page


@pytest.mark.parametrize(
    ("status", "token", "label", "counts"),
    [
        ("pass", "success", "Pass", {"Pass": 1, "Warn": 0, "Fail": 0}),
        ("warn", "warning", "Warn", {"Pass": 0, "Warn": 1, "Fail": 0}),
        ("fail", "danger", "Fail", {"Pass": 0, "Warn": 0, "Fail": 1}),
    ],
)
def test_status_borders_keep_neutral_border_and_color_left_edge(
    tmp_path: Path,
    status: str,
    token: str,
    label: str,
    counts: dict[str, int],
) -> None:
    text = f"##FastQC\t1\n>>Basic Statistics\t{status}\n>>END_MODULE\n"
    ctx = context(tmp_path, text)
    expected_color = f"var(--coda-{token})"
    expected_left_border = f"border-left-color: {expected_color};"

    badge = render(ctx, "bio.fastqc_basic_statistics", {"artifact": TYPE})
    assert badge.html is not None
    assert (
        '<span class="coda-bio-fastqc__status" '
        f'style="{expected_left_border}">{label}</span>'
    ) in badge.html

    overview = render(ctx, "bio.fastqc_overview", {"artifact": TYPE})
    assert overview.html is not None
    assert (
        '<li class="coda-bio-fastqc__overview-item" '
        f'style="border-left-color: {expected_color};">'
    ) in overview.html
    assert (
        f'<span class="coda-bio-fastqc__icon" style="color: {expected_color};">'
    ) in overview.html

    count_tokens = {
        "Pass": "success",
        "Warn": "warning",
        "Fail": "danger",
    }
    for count_label, count in counts.items():
        count_color = f"var(--coda-{count_tokens[count_label]})"
        assert (
            '<li class="coda-bio-fastqc__count" '
            f'style="border-left-color: {count_color};">'
            f'<span class="coda-bio-fastqc__count-value">{count}</span> '
            f"{count_label}</li>"
        ) in overview.html

    assert (
        '<li class="coda-bio-fastqc__count '
        'coda-bio-fastqc__count--unavailable">'
        '<span class="coda-bio-fastqc__count-value">9</span> '
        "Unavailable</li>"
    ) in overview.html

    unavailable_item = overview.html.split(
        '<li class="coda-bio-fastqc__overview-item '
        'coda-bio-fastqc__overview-item--unavailable">',
        maxsplit=1,
    )[1].split("</li>", maxsplit=1)[0]
    assert "style=" not in unavailable_item


def test_escaped_complete_table_and_caption(tmp_path: Path) -> None:
    text = (
        "##FastQC\t1\n"
        ">>Basic Statistics\tpass\n"
        "#Measure\tValue\tExtra <header>\n"
        "Filename\t<a&b>\tkeep & this\n"
        ">>END_MODULE\n"
    )
    ctx = context(tmp_path, text)
    outcome = render(
        ctx,
        "bio.fastqc_basic_statistics",
        {"artifact": TYPE, "caption": "<caption>&"},
    )

    assert outcome.html is not None
    assert "Extra &lt;header&gt;" in outcome.html
    assert "&lt;a&amp;b&gt;" in outcome.html
    assert "keep &amp; this" in outcome.html
    assert "&lt;caption&gt;&amp;" in outcome.html
    assert "Filename" in outcome.html
    assert 'data-key="Extra &lt;header&gt;"' in outcome.html
    assert 'data-type="text"' in outcome.html


def test_chart_disclosure_contains_complete_escaped_table(tmp_path: Path) -> None:
    text = (
        "##FastQC\t1\n"
        ">>Per base N content\tpass\n"
        "#Base\tN-Count\tExtra <header>\n"
        "1\t0\t<a&b>\n"
        ">>END_MODULE\n"
    )
    ctx = context(tmp_path, text)
    outcome = render(
        ctx,
        "bio.fastqc_per_base_n_content",
        {"artifact": TYPE, "include_table": True},
    )

    assert outcome.html is not None
    assert DATA_TABLE_TITLE in outcome.html
    assert (
        '<details class="coda-bio-fastqc__disclosure">'
        f"{disclosure_summary_html(ctx, 'Data table')}"
    ) in outcome.html
    assert (
        '<span class="coda-bio-fastqc__dropdown">'
        f"{ctx.icons.load('core-dropdown').markup}</span>"
    ) in outcome.html
    assert "Extra &lt;header&gt;" in outcome.html
    assert "&lt;a&amp;b&gt;" in outcome.html
    assert 'class="coda-table__controls"' in outcome.html
    assert "coda-table__sort-icon" in outcome.html
    assert outcome.html.count('data-coda-figure-theme="') == 1


def test_stylesheet_has_print_rules() -> None:
    assert ".coda-bio-fastqc__overview" in FASTQC_CSS
    assert "@media print" in FASTQC_CSS
    assert "overflow: visible" in FASTQC_CSS
    assert ".coda-bio-fastqc__table" not in FASTQC_CSS
    assert ".coda-bio-fastqc__table-wrap" not in FASTQC_CSS
    assert _TABLE.css is not None
    assert _TABLE.css in FASTQC_TABLE_CSS


def test_disclosure_summary_embeds_sanitized_icon_and_escapes_title(
    tmp_path: Path,
) -> None:
    ctx = context(tmp_path, "##FastQC\t1\n")
    icon = ctx.icons.load("core-dropdown").markup
    markup = disclosure_summary_html(ctx, "Data <table> & values")

    assert markup == (
        "<summary>"
        '<span class="coda-bio-fastqc__disclosure-title">'
        "Data &lt;table&gt; &amp; values</span>"
        f'<span class="coda-bio-fastqc__dropdown">{icon}</span>'
        "</summary>"
    )
    assert markup.count("<svg") == 1
    assert 'aria-hidden="true"' in icon
    assert 'focusable="false"' in icon
    assert 'class="coda-icon"' in icon


def test_overview_without_additional_modules_has_no_dropdown(
    tmp_path: Path,
) -> None:
    ctx = context(
        tmp_path,
        "##FastQC\t1\n>>Basic Statistics\tpass\n>>END_MODULE\n",
    )
    outcome = render(ctx, "bio.fastqc_overview", {"artifact": TYPE})

    assert outcome.status is ComponentStatus.OK
    assert outcome.html is not None
    assert ADDITIONAL_MODULES_TITLE not in outcome.html
    assert 'class="coda-bio-fastqc__dropdown"' not in outcome.html
    assert outcome.html.count('class="coda-icon"') == 1


def test_disclosure_styles_use_native_open_state() -> None:
    # Disclosure behavior is native; the icon's rotation needs no JS.
    assert ".coda-bio-fastqc__disclosure > summary" in FASTQC_CSS
    assert "list-style: none" in FASTQC_CSS
    assert (
        ".coda-bio-fastqc__disclosure > summary::-webkit-details-marker"
    ) in FASTQC_CSS
    assert ".coda-bio-fastqc__disclosure-title" in FASTQC_CSS
    assert ".coda-bio-fastqc__dropdown" in FASTQC_CSS
    assert (
        ".coda-bio-fastqc__disclosure[open] > summary > .coda-bio-fastqc__dropdown"
    ) in FASTQC_CSS
    assert "transform: rotate(180deg)" in FASTQC_CSS
    assert "prefers-reduced-motion: reduce" in FASTQC_CSS
    assert component("bio.fastqc_overview").js is None


def test_fastqc_table_uses_unrestricted_core_table_policy(
    tmp_path: Path,
) -> None:
    ctx = context(
        tmp_path,
        "##FastQC\t1\n"
        ">>Basic Statistics\tpass\n"
        "#Measure\tValue\n"
        "Filename\tsample.fastq.gz\n"
        ">>END_MODULE\n",
    )
    outcome = render(
        ctx,
        "bio.fastqc_basic_statistics",
        {"artifact": TYPE, "caption": "Author caption"},
    )

    assert outcome.html is not None
    assert '<div class="coda-table" data-copy-rows="all">' in outcome.html
    assert 'class="coda-table__viewport"' in outcome.html
    assert "data-max-visible-rows" not in outcome.html
    assert "coda-table--fixed-widths" not in outcome.html
    assert "<colgroup>" not in outcome.html
    assert "coda-table__caption" not in outcome.html
    assert ('<p class="coda-bio-fastqc__caption">Author caption</p>') in outcome.html
    assert outcome.html.count("Author caption") == 1


def test_fastqc_table_retains_original_values_and_numeric_ranks(
    tmp_path: Path,
) -> None:
    ctx = context(
        tmp_path,
        "##FastQC\t1\n"
        ">>Basic Statistics\tpass\n"
        "#Measure\tValue\tExtra\n"
        "Filename\tsample.fastq.gz\t10.14\n"
        "Encoding\tSanger / Illumina 1.9\t10.11\n"
        ">>END_MODULE\n",
    )

    outcome = render(
        ctx,
        "bio.fastqc_basic_statistics",
        {"artifact": TYPE},
    )

    assert outcome.status is ComponentStatus.OK
    assert outcome.html is not None
    assert 'data-key="Extra" data-type="numeric"' in outcome.html
    assert 'data-raw="10.14" data-sort-rank="1"' in outcome.html
    assert 'data-raw="10.11" data-sort-rank="0"' in outcome.html
    assert '<span class="coda-table__value">10.14</span>' in outcome.html
    assert '<span class="coda-table__value">10.11</span>' in outcome.html
