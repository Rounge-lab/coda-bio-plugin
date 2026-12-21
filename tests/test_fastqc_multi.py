"""Multi-FastQC selection, complete tables, figures, and registration.

Browser enhancement behavior is exercised by the documentation preview.
These tests check the plugin's data and core-integration contracts.
"""

import json
import re
import sys
from pathlib import Path
from typing import Any, cast

import pytest
from workflow_coda.artifact_store import ArtifactStore
from workflow_coda.components import (
    ComponentChrome,
    ComponentStatus,
    PlacementInfo,
    RenderedComponent,
)
from workflow_coda.context import RenderContext
from workflow_coda.core.plugin import _TABLE
from workflow_coda.errors import ArtifactReadError, ArtifactUnavailableError
from workflow_coda.icons import IconLibrary, IconSource
from workflow_coda.manifest import MANIFEST_SCHEMA_VERSION
from workflow_coda.theme import DEFAULT_THEME_PAIR

from coda_bio_plugin.fastqc import multi_figures
from coda_bio_plugin.fastqc.components import FASTQC_COMPONENTS
from coda_bio_plugin.fastqc.multi_components import FASTQC_MULTI_COMPONENTS
from coda_bio_plugin.fastqc.multi_parameters import parse_multi_parameters
from coda_bio_plugin.fastqc.multi_rendering import (
    SampleModule,
    read_cohort,
    select_modules,
)
from coda_bio_plugin.plugin import get_plugin
from coda_bio_plugin.shared.component_assets import BIO_TABLE_JS

EXAMPLE = Path("docs/examples/fastqc/fastqc_data.txt")
OVERVIEW = "bio.fastqc_multi_overview"
BASIC = "bio.fastqc_multi_basic_statistics"
N_CONTENT = "bio.fastqc_multi_per_base_n_content"
DUPLICATION = "bio.fastqc_multi_sequence_duplication_levels"

AXIS = [
    {"value": "Sample A", "token": "a"},
    {"value": "Sample B", "token": "b"},
    {"value": "Sample C", "token": "c"},
]

CHARTS: tuple[tuple[str, multi_figures.MultiFigureBuilder, int], ...] = (
    (
        "Per base sequence quality",
        multi_figures.build_per_base_sequence_quality,
        2,
    ),
    (
        "Per sequence quality scores",
        multi_figures.build_per_sequence_quality_scores,
        2,
    ),
    (
        "Per base sequence content",
        multi_figures.build_per_base_sequence_content,
        8,
    ),
    (
        "Per sequence GC content",
        multi_figures.build_per_sequence_gc_content,
        2,
    ),
    ("Per base N content", multi_figures.build_per_base_n_content, 2),
    (
        "Sequence Length Distribution",
        multi_figures.build_sequence_length_distribution,
        2,
    ),
    (
        "Sequence Duplication Levels",
        multi_figures.build_sequence_duplication_levels,
        4,
    ),
    ("Adapter Content", multi_figures.build_adapter_content, 10),
)


def context(
    tmp_path: Path,
    reports: dict[str, str],
    *,
    catalog: bool = True,
    fmt: str = "bio.fastqc",
) -> RenderContext:
    artifacts = []
    for token, text in reports.items():
        filename = f"{token}.txt"
        (tmp_path / filename).write_text(text, encoding="utf-8")
        artifacts.append(
            {
                "id": f"fastqc-{token}",
                "type": f"org.example.fastqc.{token}",
                "schema_version": "1.0",
                "path": filename,
                "format": fmt,
                "status": "complete",
            }
        )
    manifest = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "producer": {"name": "multi-fastqc-fixture", "version": "1"},
        "dimensions": {"sample": AXIS} if catalog else {},
        "artifacts": artifacts,
    }
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    return RenderContext(
        store=ArtifactStore.from_manifest_file(path),
        icons=IconLibrary((IconSource.for_plugin("core", "workflow_coda.core"),)),
    )


def parameters(**extra: Any) -> dict[str, Any]:
    return {
        "artifact": "org.example.fastqc.{sample}",
        "dimension": "sample",
        **extra,
    }


def render(
    ctx: RenderContext,
    component_id: str,
    **extra: Any,
) -> RenderedComponent:
    item = next(item for item in get_plugin().components if item.id == component_id)
    return item.render(
        ctx,
        PlacementInfo(title="Ignored placement title"),
        parameters(**extra),
    )


def modules(
    ctx: RenderContext,
    module_name: str,
) -> tuple[SampleModule, ...]:
    spec = parse_multi_parameters(ctx, N_CONTENT, parameters(), supports_table=True)
    return select_modules(
        N_CONTENT,
        read_cohort(ctx, N_CONTENT, spec),
        module_name,
    )


def report(module_name: str, body: str, status: str = "pass") -> str:
    return f"##FastQC\t0.11.9\n>>{module_name}\t{status}\n{body}>>END_MODULE\n"


def test_registration_and_core_assets() -> None:
    plugin = get_plugin()
    registered = tuple(
        item for item in plugin.components if item.id.startswith("bio.fastqc_multi_")
    )
    assert registered == FASTQC_MULTI_COMPONENTS
    assert len(registered) == 11
    assert len({item.id for item in registered}) == 11
    assert all(item.chrome is ComponentChrome.CARD for item in registered)
    assert all(item.js == BIO_TABLE_JS for item in registered)

    assert _TABLE.css is not None
    assert _TABLE.js is not None
    assert all(item.css is not None and _TABLE.css in item.css for item in registered)
    assert _TABLE.js in BIO_TABLE_JS

    single_ids = {item.id for item in FASTQC_COMPONENTS}
    assert (
        tuple(item for item in plugin.components if item.id in single_ids)
        == FASTQC_COMPONENTS
    )

    for item in registered:
        assert item.css is not None
        assert ".coda-table__presentation-background" in item.css
        assert ".coda-table__presentation-icon" in item.css
        assert ".coda-bio-fastqc-multi__additional" in item.css
        assert ".coda-bio-fastqc-multi__bar" not in item.css
        assert ".coda-bio-fastqc-multi__status-background" not in item.css


@pytest.mark.parametrize("item", FASTQC_MULTI_COMPONENTS, ids=lambda item: item.id)
def test_every_component_renders_two_reports_and_missing_sample(
    tmp_path: Path, item: Any
) -> None:
    text = EXAMPLE.read_text(encoding="utf-8")
    ctx = context(tmp_path, {"a": text, "b": text})
    result = item.render(
        ctx, PlacementInfo(title="Ignored placement title"), parameters()
    )

    assert result.status is ComponentStatus.OK
    assert result.html is not None
    assert "Ignored placement title" not in result.html
    assert all(label["value"] in result.html for label in AXIS)
    assert "Unavailable" in result.html
    assert 'class="coda-table__controls"' in result.html
    assert 'data-copy-rows="all"' in result.html
    assert "data-max-visible-rows" not in result.html

    chart = item.id not in {
        OVERVIEW,
        BASIC,
        "bio.fastqc_multi_overrepresented_sequences",
    }
    assert result.html.count('data-coda-figure-theme="') == int(chart)


@pytest.mark.parametrize("placeholder", ["sample", "sample.token"])
def test_catalog_expansion_and_defaults(tmp_path: Path, placeholder: str) -> None:
    ctx = context(tmp_path, {})
    spec = parse_multi_parameters(
        ctx,
        OVERVIEW,
        parameters(artifact=f"org.example.fastqc.{{{placeholder}}}"),
        supports_table=False,
    )
    assert [sample.binding.value for sample in spec.samples] == [
        "Sample A",
        "Sample B",
        "Sample C",
    ]
    assert [sample.artifact_type for sample in spec.samples] == [
        "org.example.fastqc.a",
        "org.example.fastqc.b",
        "org.example.fastqc.c",
    ]
    assert spec.max_visible_rows is None
    assert spec.copy_rows == "all"
    assert spec.round_digits is None


def test_explicit_axis_preserves_selection_order(tmp_path: Path) -> None:
    ctx = context(tmp_path, {})
    spec = parse_multi_parameters(
        ctx,
        OVERVIEW,
        parameters(axis=[AXIS[2], AXIS[0]]),
        supports_table=False,
    )
    assert [sample.binding.token for sample in spec.samples] == ["c", "a"]


def test_explicit_axis_without_catalog_and_value_expansion(
    tmp_path: Path,
) -> None:
    ctx = context(tmp_path, {}, catalog=False)
    spec = parse_multi_parameters(
        ctx,
        OVERVIEW,
        parameters(
            artifact="org.example.fastqc.{sample.value}",
            axis=[{"value": "alpha", "token": "a"}],
        ),
        supports_table=False,
    )
    assert spec.samples[0].artifact_type == "org.example.fastqc.alpha"


@pytest.mark.parametrize(
    "extra",
    [
        {"dimension": None},
        {"dimension": "Sample"},
        {"axis": []},
        {"axis": "a"},
        {"axis": [{"value": "Unknown", "token": "unknown"}]},
        {"axis": [{"value": "Sample A", "token": "wrong"}]},
        {"artifact": "org.example.fastqc"},
        {"artifact": "org.example.{other}.{sample}"},
        {"artifact": "org.example.{sample.unsupported}"},
        {"artifact": "org.example.{sample.value}"},
        {"caption": 3},
        {"include_table": "true"},
        {"unexpected": True},
        {"max_visible_rows": None},
        {"max_visible_rows": True},
        {"max_visible_rows": 0},
        {"max_visible_rows": -1},
        {"max_visible_rows": 1.5},
        {"max_visible_rows": "12"},
        {"copy_rows": None},
        {"copy_rows": True},
        {"copy_rows": "VISIBLE"},
        {"round_digits": True},
        {"round_digits": False},
        {"round_digits": -1},
        {"round_digits": 2.5},
        {"round_digits": "2"},
    ],
)
def test_parameter_errors_precede_malformed_artifact_reads(
    tmp_path: Path, extra: dict[str, Any]
) -> None:
    ctx = context(tmp_path, {"a": "not FastQC"})
    with pytest.raises(ValueError, match=N_CONTENT):
        render(ctx, N_CONTENT, **extra)


def test_missing_catalog_requires_explicit_axis(tmp_path: Path) -> None:
    ctx = context(tmp_path, {}, catalog=False)
    with pytest.raises(ArtifactUnavailableError, match="declares no dimension"):
        render(ctx, OVERVIEW)


@pytest.mark.parametrize("component_id", [OVERVIEW, BASIC, N_CONTENT])
def test_all_artifacts_unavailable(tmp_path: Path, component_id: str) -> None:
    result = render(context(tmp_path, {}), component_id)
    assert result.status is ComponentStatus.UNAVAILABLE
    assert result.message is not None
    assert "Sample A" in result.message


def test_missing_module_is_distinct_from_present_empty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx = context(
        tmp_path,
        {
            "a": report("Per base N content", "#Base\tN-Count\n", "warn"),
            "b": "##FastQC\t0.11.9\n",
        },
    )
    monkeypatch.setitem(sys.modules, "plotly", None)
    selected = modules(ctx, "Per base N content")
    assert selected[0].module is not None
    assert selected[0].unavailable is None
    assert selected[1].module is None
    assert "carries no module" in (selected[1].unavailable or "")
    assert selected[2].sample.report is None

    result = render(ctx, N_CONTENT)
    assert result.status is ComponentStatus.OK
    assert result.html is not None
    assert "This module contains no data rows." in result.html
    assert "carries no module" in result.html
    assert "data-coda-figure-theme" not in result.html


def test_parse_and_format_failures_are_not_unavailability(
    tmp_path: Path,
) -> None:
    ctx = context(tmp_path, {"a": "not FastQC"})
    with pytest.raises(ArtifactReadError):
        render(ctx, OVERVIEW)

    ctx = context(tmp_path, {"a": "not FastQC"}, fmt="txt")
    with pytest.raises(ValueError, match="expected 'bio.fastqc'"):
        render(ctx, OVERVIEW)


@pytest.mark.parametrize("include_table", [False, True])
def test_duplication_metadata_and_core_policy(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    include_table: bool,
) -> None:
    text = report(
        "Sequence Duplication Levels",
        "#Total Deduplicated Percentage\t62.5\n"
        "#Duplication Level\tPercentage of deduplicated\tPercentage of total\n",
        "warn",
    )
    ctx = context(tmp_path, {"a": text})
    monkeypatch.setitem(sys.modules, "plotly", None)
    result = render(
        ctx,
        DUPLICATION,
        include_table=include_table,
        max_visible_rows=2,
        copy_rows="visible",
    )
    assert result.html is not None
    page = result.html
    assert ("Reported module metadata" in page) is include_table
    assert ("Total Deduplicated Percentage" in page) is include_table
    assert ("Complete reported data tables" in page) is include_table
    assert "This module contains no data rows." in page
    assert "data-coda-figure-theme" not in page

    table_count = page.count("<table>")
    assert table_count == (3 if include_table else 1)
    assert page.count('data-copy-rows="visible"') == table_count
    assert page.count('data-max-visible-rows="2"') == table_count


def test_complete_data_keeps_all_rows_and_extra_columns(
    tmp_path: Path,
) -> None:
    text = report(
        "Per base N content",
        "#Base\tN-Count\tExtra <header>\n"
        "1\t0\tfirst & value\n"
        "2\t1\tsecond\n"
        "3\t2\tthird\n",
    )
    result = render(
        context(tmp_path, {"a": text}),
        N_CONTENT,
        include_table=True,
        max_visible_rows=1,
        copy_rows="visible",
        caption="<caption>&",
    )
    assert result.html is not None
    page = result.html
    assert "Extra &lt;header&gt;" in page
    assert "first &amp; value" in page
    assert "second" in page
    assert "third" in page
    assert "&lt;caption&gt;&amp;" in page
    assert page.count('data-max-visible-rows="1"') == 2
    assert page.count('data-copy-rows="visible"') == 2


def test_general_statistics_wide_details_and_series_bars(
    tmp_path: Path,
) -> None:
    first = report(
        "Basic Statistics",
        "#Measure\tValue\n"
        "Total Sequences\t100\n"
        "Sequences flagged as poor quality\t0\n"
        "Sequence length\t150\n"
        "%GC\t45\n"
        "Filename\t<a&b>\n",
    ) + (
        ">>Sequence Duplication Levels\twarn\n"
        "#Total Deduplicated Percentage\t62.5\n"
        ">>END_MODULE\n"
    )
    second = report(
        "Basic Statistics",
        "#Measure\tValue\n"
        "Total Sequences\t50\n"
        "Sequences flagged as poor quality\t1\n"
        "Sequence length\t100-150\n"
        "%GC\t55\n"
        "Encoding\tSanger\n",
    )
    ctx = context(tmp_path, {"a": first, "b": second})
    result = render(ctx, BASIC)
    assert result.html is not None
    page = result.html

    assert page.count("<table>") == 2
    assert 'data-key="Status"' in page
    assert 'data-key="Availability"' in page
    assert 'data-key="Filename"' in page
    assert 'data-key="Encoding"' in page
    assert 'data-key="Measure"' not in page
    assert 'data-key="Value"' not in page
    assert "&lt;a&amp;b&gt;" in page
    assert "100-150" in page
    assert "37.5" in page

    decorated_cells = re.findall(
        r"<td\b[^>]*coda-table__decorated[^>]*>",
        page,
    )
    assert decorated_cells
    assert all(
        "--coda-table-color: var(--coda-series-1);" in cell for cell in decorated_cells
    )
    assert any("--coda-table-fraction: 0.45;" in cell for cell in decorated_cells)
    assert any("--coda-table-fraction: 0.375;" in cell for cell in decorated_cells)
    assert any("--coda-table-fraction: 0.5;" in cell for cell in decorated_cells)

    assert 'data-key="Sequence length" data-type="text"' in page
    length_cells = re.findall(
        r'<td data-raw="(?:150|100-150)"[^>]*>',
        page,
    )
    assert len(length_cells) == 2
    assert all("coda-table__decorated" not in cell for cell in length_cells)

    assert "--bio-multi-" not in page
    assert "coda-bio-fastqc-multi__bar" not in page


@pytest.mark.parametrize(
    ("status", "token", "icon", "label"),
    [
        ("pass", "success", "core-check", "Pass"),
        ("warn", "warning", "core-info", "Warn"),
        ("fail", "danger", "core-warning", "Fail"),
    ],
)
def test_overview_status_background_and_icon(
    tmp_path: Path,
    status: str,
    token: str,
    icon: str,
    label: str,
) -> None:
    ctx = context(
        tmp_path,
        {"a": report("Basic Statistics", "", status)},
    )
    result = render(ctx, OVERVIEW)
    assert result.html is not None
    assert (f"--coda-table-presentation-color: var(--coda-{token});") in result.html
    assert 'class="coda-table__presentation-background"' in result.html
    assert 'class="coda-table__presentation-icon"' in result.html
    assert f'data-raw="{label}"' in result.html
    assert ctx.icons.load(icon).markup in result.html
    assert label in result.html
    assert 'class="coda-bio-fastqc-multi__status"' not in result.html


@pytest.mark.parametrize(
    ("module_name", "builder", "trace_count"),
    CHARTS,
    ids=[entry[0] for entry in CHARTS],
)
def test_all_figures_preserve_theme_binding_contract(
    tmp_path: Path,
    module_name: str,
    builder: multi_figures.MultiFigureBuilder,
    trace_count: int,
) -> None:
    text = EXAMPLE.read_text(encoding="utf-8")
    ctx = context(tmp_path, {"a": text, "b": text})
    figure, description, binding = builder(
        DEFAULT_THEME_PAIR, modules(ctx, module_name)
    )
    figure = cast(Any, figure)
    assert len(figure.data) == trace_count
    assert "2 samples with supplied rows" in description
    assert len(binding.light.traces) == trace_count
    assert len(binding.dark.traces) == trace_count
    assert set(binding.light.layout) == set(binding.dark.layout)

    for style in (binding.light, binding.dark):
        assert not any(
            key.endswith((".range", ".domain", ".autorange", ".categoryarray"))
            for key in style.layout
        )
        for updates in style.traces:
            assert not {"x", "y", "z", "customdata", "visible", "name"}.intersection(
                updates
            )


def test_line_exact_bins_remain_gaps(tmp_path: Path) -> None:
    ctx = context(
        tmp_path,
        {
            "a": report(
                "Sequence Length Distribution",
                "#Length\tCount\n10-14\t4\n20\t8\n",
            ),
            "b": report(
                "Sequence Length Distribution",
                "#Length\tCount\n15-19\t3\n20\t5\n",
                "warn",
            ),
        },
    )
    figure, _, _ = multi_figures.build_sequence_length_distribution(
        DEFAULT_THEME_PAIR, modules(ctx, "Sequence Length Distribution")
    )
    figure = cast(Any, figure)
    first, second = figure.data
    assert list(first.x) == ["10-14", "15-19", "20"]
    assert list(first.y) == [4.0, None, 8.0]
    assert list(second.y) == [None, 3.0, 5.0]
    assert first.connectgaps is False
    assert figure.layout.legend.groupclick == "toggleitem"


def test_adapter_missing_columns_and_bins_remain_blank(
    tmp_path: Path,
) -> None:
    ctx = context(
        tmp_path,
        {
            "a": report("Adapter Content", "#Position\tAdapter A\n1\t10\n"),
            "b": report("Adapter Content", "#Position\tAdapter B\n2\t20\n", "fail"),
        },
    )
    figure, _, binding = multi_figures.build_adapter_content(
        DEFAULT_THEME_PAIR, modules(ctx, "Adapter Content")
    )
    figure = cast(Any, figure)
    assert len(figure.data) == 4
    assert [list(row) for row in figure.data[0].z] == [[10.0, None], [None, None]]
    assert [list(row) for row in figure.data[2].z] == [[None, None], [None, 20.0]]
    assert [list(row) for row in figure.data[1].z] == [[0], [2]]
    assert figure.data[0].zmin == 0
    assert figure.data[0].zmax == 100
    assert figure.layout.xaxis.type == "category"
    assert figure.layout.xaxis.title.text is None
    assert figure.layout.xaxis3.title.text == "Position"
    assert figure.layout.annotations[2].y > figure.layout.yaxis3.domain[1]
    assert "annotations[2].font.color" in binding.dark.layout


@pytest.mark.parametrize(
    ("digits", "expected"),
    [
        (None, "45.6789"),
        (0, "46"),
        (2, "45.68"),
    ],
)
def test_basic_statistics_rounding_preserves_bars_and_text(
    tmp_path: Path,
    digits: int | None,
    expected: str,
) -> None:
    text = report(
        "Basic Statistics",
        "#Measure\tValue\n"
        "Total Sequences\t100\n"
        "Sequences flagged as poor quality\t0\n"
        "Sequence length\t100-150\n"
        "%GC\t45.6789\n",
    )
    ctx = context(tmp_path, {"a": text})
    extra = {} if digits is None else {"round_digits": digits}

    result = render(ctx, BASIC, **extra)

    assert result.html is not None
    page = result.html
    assert f">{expected}</span>" in page
    expected_total = "100" if digits in (None, 0) else "100.00"
    assert f">{expected_total}</span>" in page
    assert 'data-raw="100" data-sort-rank="0"' in page
    assert ">100-150</span>" in page
    assert "Sample A" in page
    assert 'data-raw="45.6789" data-sort-rank="0"' in page
    assert "--coda-table-fraction: 0.456789;" in page
    assert "--coda-table-color: var(--coda-series-1);" in page


def test_overview_rounding_preserves_version_text(tmp_path: Path) -> None:
    ctx = context(
        tmp_path,
        {"a": report("Basic Statistics", "")},
    )

    result = render(ctx, OVERVIEW, round_digits=0)

    assert result.html is not None
    assert ">0.11.9</span>" in result.html


def test_numeric_missing_values_keep_numeric_sorting(
    tmp_path: Path,
) -> None:
    text = report(
        "Basic Statistics",
        "#Measure\tValue\n"
        "Total Sequences\t100\n"
        "Sequences flagged as poor quality\t0\n"
        "Sequence length\t150\n"
        "%GC\t45\n",
    )
    result = render(context(tmp_path, {"a": text}), BASIC)

    assert result.html is not None
    page = result.html
    assert 'data-key="Total sequences" data-type="numeric"' in page
    assert 'data-raw="100" data-sort-rank="0"' in page
    assert 'data-raw="Unavailable" data-missing="true"' in page

    # Missing numeric cells carry metadata, not invented magnitude.
    missing_cells = re.findall(
        r'<td data-raw="Unavailable" data-missing="true"[^>]*>',
        page,
    )
    assert missing_cells
    assert all("coda-table__decorated" not in cell for cell in missing_cells)


def test_unavailable_status_has_no_presentation(
    tmp_path: Path,
) -> None:
    ctx = context(
        tmp_path,
        {"a": report("Basic Statistics", "", "pass")},
    )
    result = render(ctx, OVERVIEW)

    assert result.html is not None
    page = result.html
    unavailable_cells = re.findall(
        r'<td data-raw="Unavailable"[^>]*>.*?</td>',
        page,
        flags=re.DOTALL,
    )
    assert unavailable_cells
    assert all(
        "coda-table__presentation-" not in cell and "coda-table__presented" not in cell
        for cell in unavailable_cells
    )


def test_additional_statistics_preserve_numeric_looking_literals(
    tmp_path: Path,
) -> None:
    text = report(
        "Basic Statistics",
        "#Measure\tValue\nFilename\t001.20\nEncoding\tNA\n",
    )
    result = render(
        context(tmp_path, {"a": text}),
        BASIC,
        round_digits=0,
    )

    assert result.html is not None
    details = result.html.split(
        "<summary>Additional reported statistics</summary>",
        maxsplit=1,
    )[1].split("</details>", maxsplit=1)[0]

    assert 'data-key="Filename" data-type="text"' in details
    assert 'data-key="Encoding" data-type="text"' in details
    assert (
        '<td data-raw="001.20"><span class="coda-table__value">001.20</span></td>'
    ) in details
    assert (
        '<td data-raw="NA"><span class="coda-table__value">NA</span></td>'
    ) in details
    assert "data-sort-rank" not in details
    assert "data-missing" not in details


def test_mixed_sequence_lengths_preserve_source_and_disable_bars(
    tmp_path: Path,
) -> None:
    ctx = context(
        tmp_path,
        {
            "a": report(
                "Basic Statistics",
                "#Measure\tValue\nSequence length\t150\n",
            ),
            "b": report(
                "Basic Statistics",
                "#Measure\tValue\nSequence length\t100-150\n",
            ),
        },
    )
    result = render(ctx, BASIC, round_digits=2)

    assert result.html is not None
    page = result.html
    assert 'data-key="Sequence length" data-type="text"' in page

    numeric_cell = re.search(
        r'<td data-raw="150"[^>]*>.*?</td>',
        page,
        flags=re.DOTALL,
    )
    range_cell = re.search(
        r'<td data-raw="100-150"[^>]*>.*?</td>',
        page,
        flags=re.DOTALL,
    )
    assert numeric_cell is not None
    assert range_cell is not None
    assert ">150.00</span>" in numeric_cell.group()
    assert ">100-150</span>" in range_cell.group()

    for cell in (numeric_cell.group(), range_cell.group()):
        assert "data-sort-rank" not in cell
        assert "coda-table__decoration" not in cell


def test_multi_table_limits_preserve_all_source_rows(
    tmp_path: Path,
) -> None:
    text = report(
        "Basic Statistics",
        "#Measure\tValue\nTotal Sequences\t100\n",
    )
    result = render(
        context(tmp_path, {"a": text, "b": text}),
        BASIC,
        max_visible_rows=1,
        copy_rows="visible",
    )

    assert result.html is not None
    page = result.html
    assert 'data-max-visible-rows="1"' in page
    assert 'data-copy-rows="visible"' in page
    assert all(f'data-raw="{binding["value"]}"' in page for binding in AXIS)
    assert "max-height" not in page
