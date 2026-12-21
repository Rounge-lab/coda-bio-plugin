"""Multi-CheckV selection, provenance, percentages, and core integration."""

import json
import sys
from pathlib import Path
from typing import Any, cast

import pytest
from workflow_coda.artifact_store import ArtifactStore, JsonValue
from workflow_coda.cli import main
from workflow_coda.components import (
    ComponentChrome,
    ComponentStatus,
    PlacementInfo,
    RenderedComponent,
)
from workflow_coda.context import RenderContext
from workflow_coda.core.plugin import _TABLE
from workflow_coda.errors import ArtifactReadError
from workflow_coda.icons import IconLibrary, IconSource
from workflow_coda.layout import LAYOUT_SCHEMA_VERSION
from workflow_coda.manifest import MANIFEST_SCHEMA_VERSION
from workflow_coda.theme import DEFAULT_THEME_PAIR

from coda_bio_plugin.checkv.cohort import pooled_data, read_cohort
from coda_bio_plugin.checkv.components import CHECKV_COMPONENTS, _spec
from coda_bio_plugin.checkv.figures import (
    build_completeness_contamination,
    build_length_by_quality,
)
from coda_bio_plugin.checkv.multi_components import CHECKV_MULTI_COMPONENTS
from coda_bio_plugin.checkv.multi_figures import build_percentages
from coda_bio_plugin.checkv.multi_tables import count_data
from coda_bio_plugin.checkv.parser import QUALITY_ORDER, QUALITY_TOKENS, CheckvCell
from coda_bio_plugin.checkv.tables import Column, decorated_table_html
from coda_bio_plugin.plugin import get_plugin
from coda_bio_plugin.shared.component_assets import BIO_TABLE_JS
from coda_bio_plugin.shared.rendering import TablePolicy

OVERVIEW = "bio.checkv_multi_overview"
METHODS = "bio.checkv_multi_completeness_methods"
SOURCE = "bio.checkv_multi_quality_summary"
LENGTH = "bio.checkv_length_by_quality"
SCATTER = "bio.checkv_completeness_contamination"

AXIS = [
    {"value": "Sample A", "token": "a"},
    {"value": "Sample B", "token": "b"},
    {"value": "Sample C", "token": "c"},
]

HEADER = (
    "contig_id\tcontig_length\tprovirus\tproviral_length\tgene_count\t"
    "viral_genes\thost_genes\tcheckv_quality\tmiuvig_quality\t"
    "completeness\tcompleteness_method\tcontamination\tkmer_freq\twarnings"
)

FIRST = (
    HEADER + "\n" + "shared\t10000\tNo\tNA\t10\t3\t0\tHigh-quality\tHigh-quality\t"
    "95.125\tAAI-based (high-confidence)\t0.0\t1.0\t\n"
    + "fragment\t5000\tYes\t3000\t5\t1\t1\tLow-quality\tGenome-fragment\t"
    "30.0\tHMM-based (lower-bound)\t40.0\t1.0\twarning & detail\n"
)

SECOND = (
    HEADER + "\n" + "shared\t8000\tNo\tNA\t8\t0\t0\tNot-determined\tGenome-fragment\t"
    "NA\tNA\t0.0\t1.0\tno viral genes detected\n"
)


def context(
    tmp_path: Path,
    reports: dict[str, str],
    *,
    fmt: str = "bio.checkv_quality_summary",
) -> RenderContext:
    artifacts = []
    for token, text in reports.items():
        filename = f"{token}.tsv"
        (tmp_path / filename).write_text(text, encoding="utf-8")
        artifacts.append(
            {
                "id": f"checkv-{token}",
                "type": f"org.example.checkv.{token}",
                "schema_version": "1.0",
                "path": filename,
                "format": fmt,
                "status": "complete",
            }
        )

    manifest = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "producer": {"name": "multi-checkv-fixture", "version": "1"},
        "dimensions": {"sample": AXIS},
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
        "artifact": "org.example.checkv.{sample}",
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


def cohort(ctx: RenderContext, **extra: Any) -> Any:
    params = parameters(**extra)
    return read_cohort(
        ctx,
        OVERVIEW,
        params,
        _spec(OVERVIEW, params, multi=True),
    )


def test_registration_and_assets() -> None:
    plugin = get_plugin()
    ids = [item.id for item in plugin.components]
    assert len(ids) == len(set(ids))

    registered = tuple(
        item for item in plugin.components if item.id.startswith("bio.checkv_multi_")
    )
    assert registered == CHECKV_MULTI_COMPONENTS
    assert len(registered) == 3
    assert all(item.chrome is ComponentChrome.CARD for item in registered)
    assert all(item.js == BIO_TABLE_JS for item in registered)

    assert _TABLE.css is not None
    assert _TABLE.js is not None
    assert all(item.css is not None and _TABLE.css in item.css for item in registered)
    assert _TABLE.js in BIO_TABLE_JS

    single_ids = {item.id for item in CHECKV_COMPONENTS}
    assert (
        tuple(item for item in plugin.components if item.id in single_ids)
        == CHECKV_COMPONENTS
    )


@pytest.mark.parametrize("component_id", [OVERVIEW, METHODS, SOURCE, LENGTH, SCATTER])
def test_components_render_partial_cohort(
    tmp_path: Path,
    component_id: str,
) -> None:
    result = render(context(tmp_path, {"a": FIRST, "b": SECOND}), component_id)
    assert result.status is ComponentStatus.OK
    assert result.html is not None
    assert "Ignored placement title" not in result.html
    assert "Sample C" in result.html
    assert "Unavailable samples omitted" in result.html
    assert 'data-key="Availability"' not in result.html

    expected_chart = component_id != SOURCE
    assert result.html.count('data-coda-figure-theme="') == int(expected_chart)


@pytest.mark.parametrize("placeholder", ["sample", "sample.token"])
def test_selection_order_and_expansion(tmp_path: Path, placeholder: str) -> None:
    samples = cohort(
        context(tmp_path, {"a": FIRST, "b": SECOND}),
        artifact=f"org.example.checkv.{{{placeholder}}}",
        axis=[AXIS[1], AXIS[0]],
    )
    assert [sample.address.binding.token for sample in samples] == ["b", "a"]
    assert [sample.address.artifact_type for sample in samples] == [
        "org.example.checkv.b",
        "org.example.checkv.a",
    ]


def test_empty_and_missing_artifacts_remain_distinct(tmp_path: Path) -> None:
    samples = cohort(context(tmp_path, {"a": FIRST, "b": HEADER + "\n"}))
    assert samples[0].report is not None
    assert samples[1].report is not None
    assert samples[1].report.rows == ()
    assert samples[1].unavailable is None
    assert samples[2].report is None
    assert samples[2].unavailable is not None

    categories, counts = count_data(samples, methods=False)
    assert counts[1] is not None
    assert all(counts[1][category] == 0 for category in categories)
    assert counts[2] is None


@pytest.mark.parametrize("component_id", [OVERVIEW, METHODS, SOURCE, LENGTH, SCATTER])
def test_all_artifacts_unavailable(tmp_path: Path, component_id: str) -> None:
    result = render(context(tmp_path, {}), component_id)
    assert result.status is ComponentStatus.UNAVAILABLE
    assert result.message is not None
    assert "Sample A" in result.message


@pytest.mark.parametrize("component_id", [OVERVIEW, METHODS, SOURCE, LENGTH, SCATTER])
def test_empty_cohort_does_not_require_plotly(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    component_id: str,
) -> None:
    ctx = context(tmp_path, {"a": HEADER + "\n"})
    monkeypatch.setitem(sys.modules, "plotly", None)

    result = render(ctx, component_id)
    assert result.status is ComponentStatus.OK
    assert result.html is not None
    assert "data-coda-figure-theme" not in result.html


@pytest.mark.parametrize(
    "extra",
    [
        {"dimension": None},
        {"axis": []},
        {"axis": "a"},
        {"axis": [{"value": "Sample A", "token": "wrong"}]},
        {"artifact": "org.example.checkv"},
        {"artifact": "org.example.{other}.{sample}"},
        {"unexpected": True},
        {"caption": 3},
        {"max_visible_rows": 0},
        {"copy_rows": "VISIBLE"},
        {"round_digits": True},
    ],
)
def test_invalid_parameters_precede_artifact_reads(
    tmp_path: Path,
    extra: dict[str, Any],
) -> None:
    ctx = context(tmp_path, {"a": "not a CheckV report"})
    with pytest.raises(ValueError, match=OVERVIEW):
        render(ctx, OVERVIEW, **extra)


@pytest.mark.parametrize(
    "extra",
    [
        {"kind": "histogram"},
        {"group_by": "sample"},
        {"length_field": "host_length"},
        {"include_table": True},
        {"max_visible_rows": 10},
    ],
)
def test_length_options_rejected_before_reads(
    tmp_path: Path,
    extra: dict[str, Any],
) -> None:
    ctx = context(tmp_path, {"a": "not a CheckV report"})
    with pytest.raises(ValueError, match=LENGTH):
        render(ctx, LENGTH, **extra)


def test_parse_and_format_errors_are_not_unavailability(tmp_path: Path) -> None:
    with pytest.raises(ArtifactReadError):
        render(context(tmp_path, {"a": "not a CheckV report"}), OVERVIEW)

    with pytest.raises(ValueError, match="bio.checkv_quality_summary"):
        render(context(tmp_path, {"a": FIRST}, fmt="txt"), OVERVIEW)


def test_pooled_rows_keep_original_owners_and_duplicate_ids(tmp_path: Path) -> None:
    samples = cohort(context(tmp_path, {"a": FIRST, "b": SECOND}))
    data = pooled_data(samples)
    assert len(data.rows) == 3
    assert [data.cell(row, "contig_id").text for row in data.rows] == [
        "shared",
        "fragment",
        "shared",
    ]
    assert [data.cell(row, "contig_length").number for row in data.rows] == [
        10000,
        5000,
        8000,
    ]
    assert [data.labels[id(row)] for row in data.rows] == [
        "Sample A",
        "Sample A",
        "Sample B",
    ]

    for sample in samples:
        if sample.report is not None:
            for row in sample.report.rows:
                assert data.owners[id(row)] is sample.report


@pytest.mark.parametrize("methods", [False, True])
def test_horizontal_percentages_and_presentation_only_theme(
    tmp_path: Path,
    methods: bool,
) -> None:
    samples = cohort(context(tmp_path, {"a": FIRST, "b": SECOND}))
    figure, _, binding = build_percentages(
        DEFAULT_THEME_PAIR,
        samples,
        "sample",
        methods=methods,
    )
    payload = cast(Any, figure).to_plotly_json()
    assert payload["layout"]["barmode"] == "stack"
    assert payload["layout"]["bargap"] <= 0.1
    assert payload["layout"]["xaxis"]["range"] == [0, 100]
    assert payload["layout"]["yaxis"]["autorange"] == "reversed"

    totals = [0.0, 0.0]
    for trace in payload["data"]:
        assert trace["orientation"] == "h"
        assert list(trace["y"]) == ["Sample A", "Sample B"]
        assert list(trace["customdata"])[0][1] == 2
        assert list(trace["customdata"])[1][1] == 1
        for index, value in enumerate(trace["x"]):
            totals[index] += value
    assert totals == pytest.approx([100, 100])

    for style in (binding.light, binding.dark):
        assert len(style.traces) == len(payload["data"])
        assert not any(
            key.endswith((".range", ".autorange", ".categoryarray"))
            for key in style.layout
        )
        for updates in style.traces:
            assert not {"x", "y", "customdata", "visible", "name"}.intersection(updates)


def test_empty_artifact_has_no_percentage_bar(tmp_path: Path) -> None:
    samples = cohort(context(tmp_path, {"a": FIRST, "b": HEADER + "\n"}))
    figure, _, _ = build_percentages(
        DEFAULT_THEME_PAIR, samples, "sample", methods=False
    )
    for trace in cast(Any, figure).data:
        assert list(trace.y) == ["Sample A"]


def test_pooled_figure_hover_retains_samples_and_original_values(
    tmp_path: Path,
) -> None:
    data = pooled_data(cohort(context(tmp_path, {"a": FIRST, "b": SECOND})))
    figure, _, _ = build_length_by_quality(
        DEFAULT_THEME_PAIR,
        data,
        kind="box",
        group_by="none",
        length_field="contig_length",
        sample_labels=data.labels,
    )
    traces = cast(Any, figure).data
    hover_rows = [row for trace in traces for row in trace.customdata]
    assert sorted(row[9] for row in hover_rows) == [
        "Sample A",
        "Sample A",
        "Sample B",
    ]
    assert sorted(row[1] for row in hover_rows) == ["10000", "5000", "8000"]
    assert all("Sample: %{customdata[9]}" in trace.hovertemplate for trace in traces)

    figure, _, _ = build_completeness_contamination(
        DEFAULT_THEME_PAIR,
        data,
        group_by="none",
        sample_labels=data.labels,
    )
    traces = cast(Any, figure).data
    hover_rows = [row for trace in traces for row in trace.customdata]
    assert len(hover_rows) == 2
    assert all(row[9] == "Sample A" for row in hover_rows)
    assert any(row[6] == "95.125" for row in hover_rows)


def test_combined_source_preserves_columns_and_core_policy(tmp_path: Path) -> None:
    first = FIRST.replace(HEADER, HEADER + "\tExtra <header>")
    lines = first.splitlines()
    first = (
        "\n".join([lines[0], *(line + "\tkeep & value" for line in lines[1:])]) + "\n"
    )

    result = render(
        context(tmp_path, {"a": first, "b": SECOND}),
        SOURCE,
        max_visible_rows=1,
        copy_rows="visible",
        caption="<caption>&",
    )
    assert result.html is not None
    page = result.html
    assert "Extra &lt;header&gt;" in page
    assert "keep &amp; value" in page
    assert "Column not supplied" in page
    assert "&lt;caption&gt;&amp;" in page
    assert "95.125" in page
    assert "fragment" in page
    assert 'data-max-visible-rows="1"' in page
    assert 'data-copy-rows="visible"' in page
    assert 'class="coda-table__controls"' in page


@pytest.mark.parametrize("include_table", [False, True])
def test_scatter_disclosure_and_length_has_no_table(
    tmp_path: Path,
    include_table: bool,
) -> None:
    ctx = context(tmp_path, {"a": FIRST, "b": SECOND})
    result = render(ctx, SCATTER, include_table=include_table)
    assert result.html is not None
    assert ("Complete source data" in result.html) is include_table
    assert ("<table" in result.html) is include_table

    length = render(ctx, LENGTH)
    assert length.html is not None
    assert "<table" not in length.html
    assert "<details" not in length.html


def test_total_column_uses_first_series_and_quality_tokens(tmp_path: Path) -> None:
    ctx = context(tmp_path, {"a": FIRST, "b": SECOND})
    result = render(ctx, OVERVIEW)
    assert result.html is not None

    table = result.html.split("<thead>", 1)[1].split("</table>", 1)[0]
    headers, body = table.split("</thead>", 1)
    assert 'data-key="Total sequences"' in headers

    for row in body.split("<tr>")[1:]:
        cells = row.split("<td")[1:]
        assert len(cells) == len(QUALITY_ORDER) + 2

        for index, quality in enumerate(QUALITY_ORDER, start=1):
            token = QUALITY_TOKENS[quality]
            assert f"--coda-table-color: var(--coda-{token});" in cells[index]

        assert "--coda-table-color: var(--coda-series-1);" in cells[-1]


@pytest.mark.parametrize(
    ("digits", "expected"),
    [(None, "95.125"), (0, "95"), (2, "95.12")],
)
def test_table_rounding_does_not_change_bar_fraction(
    tmp_path: Path,
    digits: int | None,
    expected: str,
) -> None:
    ctx = context(tmp_path, {})
    page = decorated_table_html(
        ctx,
        (Column("Completeness", bars=True, maximum=100, series_index=0),),
        ((CheckvCell("95.125", 95.125),),),
        policy=TablePolicy(round_digits=digits),
    )

    assert f">{expected}</span>" in page
    assert "--coda-table-fraction: 0.95125;" in page
    assert 'data-raw="95.125" data-sort-rank="0"' in page
    assert 'data-type="numeric"' in page


def test_table_escapes_labels_and_non_numeric_cells(tmp_path: Path) -> None:
    ctx = context(tmp_path, {})
    page = decorated_table_html(
        ctx,
        (Column('Extra <header> & "quoted"', bars=True),),
        ((CheckvCell("<value>&"),),),
    )

    assert "Extra &lt;header&gt; &amp; &quot;quoted&quot;" in page
    assert "&lt;value&gt;&amp;" in page
    assert 'data-type="text"' in page
    assert 'class="coda-table__decoration"' not in page


def test_table_rejects_mismatched_shapes(tmp_path: Path) -> None:
    ctx = context(tmp_path, {})
    columns = (Column("Value"),)
    rows = ((CheckvCell("1", 1),),)

    with pytest.raises(ValueError, match="column count"):
        decorated_table_html(ctx, columns, ((CheckvCell("1"), CheckvCell("2")),))

    with pytest.raises(ValueError, match="row count"):
        decorated_table_html(ctx, columns, rows, row_maxima=())


@pytest.mark.parametrize("item", CHECKV_COMPONENTS, ids=lambda item: item.id)
def test_single_components_still_render(tmp_path: Path, item: Any) -> None:
    ctx = context(tmp_path, {"a": FIRST})
    result = item.render(
        ctx,
        PlacementInfo(title="Ignored placement title"),
        {"artifact": "org.example.checkv.a"},
    )

    assert result.status is ComponentStatus.OK
    assert result.html is not None
    assert "Ignored placement title" not in result.html
    assert "Samples included" not in result.html
    assert "Unavailable samples omitted" not in result.html
    assert "Sample: %{customdata[9]}" not in result.html

    if item.id == LENGTH:
        assert "<table" not in result.html
        assert "<details" not in result.html


@pytest.mark.parametrize("component_id", [LENGTH, SCATTER])
def test_single_charts_reject_axis_without_dimension(
    tmp_path: Path,
    component_id: str,
) -> None:
    ctx = context(tmp_path, {"a": "malformed"})
    item = next(item for item in get_plugin().components if item.id == component_id)

    with pytest.raises(ValueError, match="'axis' requires 'dimension'"):
        item.render(
            ctx,
            PlacementInfo(title="Ignored placement title"),
            {
                "artifact": "org.example.checkv.a",
                "axis": cast(JsonValue, AXIS),
            },
        )


def test_single_overview_has_five_kpi_tiles(tmp_path: Path) -> None:
    ctx = context(tmp_path, {"a": FIRST})
    item = next(
        item for item in get_plugin().components if item.id == "bio.checkv_overview"
    )
    result = item.render(
        ctx,
        PlacementInfo(title="Ignored placement title"),
        {"artifact": "org.example.checkv.a"},
    )

    assert result.html is not None
    stats = result.html.split('<dl class="coda-bio-checkv__stats">', maxsplit=1)[
        1
    ].split("</dl>", maxsplit=1)[0]
    assert stats.count('<dt class="coda-bio-checkv__stat-title">') == 5
    assert stats.count('<dd class="coda-bio-checkv__stat-value">') == 5
    assert "Samples included" not in stats


def test_cli_build_multi_components_and_repeated_chart(tmp_path: Path) -> None:
    context(tmp_path, {"a": FIRST, "b": SECOND})
    manifest_path = tmp_path / "manifest.json"
    layout_path = tmp_path / "layout.yaml"
    output = tmp_path / "report.html"

    component_ids = [OVERVIEW, METHODS, SOURCE, LENGTH, SCATTER]
    placements = "".join(
        f"      - id: {component_id}\n"
        "        parameters:\n"
        '          artifact: "org.example.checkv.{sample}"\n'
        "          dimension: sample\n"
        + ("          include_table: true\n" if component_id == SCATTER else "")
        for component_id in component_ids
    )

    layout_path.write_text(
        f'schema_version: "{LAYOUT_SCHEMA_VERSION}"\n'
        "title: Multi-CheckV integration\n"
        "theme:\n"
        "  light: default\n"
        "  dark: default-dark\n"
        "tabs:\n"
        "  - title: Results\n"
        "    components:\n"
        f"{placements}"
        f"      - id: {LENGTH}\n"
        "        parameters:\n"
        '          artifact: "org.example.checkv.{sample.token}"\n'
        "          dimension: sample\n"
        "          axis:\n"
        "            - value: Sample B\n"
        "              token: b\n"
        "            - value: Sample A\n"
        "              token: a\n"
        "  - title: Diagnostics\n"
        "    components:\n"
        "      - type: diagnostics\n",
        encoding="utf-8",
    )

    main(["build", str(manifest_path), str(layout_path), "-o", str(output)])
    page = output.read_text(encoding="utf-8")

    for component_id in component_ids:
        assert f'data-component="{component_id}"' in page
        assert page.count(f"/* {component_id} */") == 1

    assert page.count(f'data-component="{LENGTH}"') == 2
    assert page.count('class="coda-figure"') == 5
    assert page.count('data-coda-figure-theme="') == 5
    assert "Complete source data" in page
    assert "Sample A" in page
    assert "Sample B" in page
    assert "Sample C" in page
    assert "Column not supplied" in page
    assert "Plotly.newPlot" in page
    assert "warning &amp; detail" in page


def test_literal_identifiers_and_metadata_are_not_inferred(tmp_path: Path) -> None:
    ctx = context(tmp_path, {})
    page = decorated_table_html(
        ctx,
        (
            Column("Contig"),
            Column("Future metadata"),
            Column("Length", bars=True),
        ),
        (
            (
                CheckvCell("1.20"),
                CheckvCell("123.456"),
                CheckvCell("10", 10),
            ),
        ),
        policy=TablePolicy(round_digits=0),
    )

    assert 'data-key="Contig" data-type="text"' in page
    assert 'data-key="Future metadata" data-type="text"' in page
    assert ">1.20</span>" in page
    assert ">123.456</span>" in page
    assert page.count('class="coda-table__decoration"') == 1


def test_numeric_missing_values_preserve_distinct_source_text(
    tmp_path: Path,
) -> None:
    ctx = context(tmp_path, {})
    page = decorated_table_html(
        ctx,
        (Column("Value", bars=True),),
        (
            (CheckvCell("10", 10),),
            (CheckvCell("NA"),),
            (CheckvCell("Column not supplied"),),
        ),
    )

    assert 'data-key="Value" data-type="numeric"' in page
    assert 'data-raw="10" data-sort-rank="0"' in page
    assert 'data-raw="NA" data-missing="true"' in page
    assert 'data-raw="Column not supplied" data-missing="true"' in page
    assert page.count('class="coda-table__decoration"') == 1


def test_mixed_row_scales_preserve_fixed_percentage_maximum(
    tmp_path: Path,
) -> None:
    ctx = context(tmp_path, {})
    page = decorated_table_html(
        ctx,
        (
            Column("Metric"),
            Column("A", bars=True),
            Column("B", bars=True),
        ),
        (
            (
                CheckvCell("Sequence count"),
                CheckvCell("1", 1),
                CheckvCell("3", 3),
            ),
            (
                CheckvCell("Percentage"),
                CheckvCell("25", 25),
                CheckvCell("75", 75),
            ),
        ),
        row_maxima=(3, 100),
    )

    count_row, percentage_row = page.split("<tbody>", 1)[1].split("<tr>")[1:]
    assert "--coda-table-fraction: 0.333333;" in count_row
    assert "--coda-table-fraction: 1;" in count_row
    assert "--coda-table-fraction: 0.25;" in percentage_row
    assert "--coda-table-fraction: 0.75;" in percentage_row
