"""Taxonomy components exercised through registration and real stores."""

import json
import re
import sys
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

from coda_bio_plugin.plugin import get_plugin
from coda_bio_plugin.shared.component_assets import BIO_CSS, BIO_TABLE_CSS, BIO_TABLE_JS
from coda_bio_plugin.taxonomy.components import TAXONOMY_COMPONENTS

TABLE = "bio.taxonomy_table"
SUNBURST = "bio.taxonomy_sunburst"
MULTI = "bio.taxonomy_multi_abundance"
TYPE = "org.example.taxonomy"

AXIS = [
    {"value": "Profile A", "token": "a"},
    {"value": "Profile B", "token": "b"},
    {"value": "Profile C", "token": "c"},
]


def metadata(*, units: str = "percent") -> str:
    return (
        "# schema_version=1.0\n"
        "# ranks=domain,genus\n"
        f"# units={units}\n"
        "# denominator=supplied_features\n"
        "# completeness=subset\n"
    )


def compact(body: str = "", *, units: str = "percent") -> str:
    return metadata(units=units) + "feature_id\tdomain\tgenus\tabundance\n" + body


def explicit(body: str = "") -> str:
    return (
        metadata()
        + "node_id\tparent_id\tnode_kind\trank\tname\tabundance\tvalue_kind\n"
        + body
    )


def context(
    tmp_path: Path,
    reports: dict[str, str],
    *,
    fmt: str = "bio.taxonomy_abundance",
    status: str = "complete",
    multi: bool = False,
) -> RenderContext:
    artifacts = []
    for token, text in reports.items():
        filename = f"{token}.tsv"
        (tmp_path / filename).write_text(text, encoding="utf-8")
        artifacts.append(
            {
                "id": f"taxonomy-{token}",
                "type": f"{TYPE}.{token}" if multi else TYPE,
                "schema_version": "1.0",
                "path": filename,
                "format": fmt,
                "status": status,
            }
        )

    manifest = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "producer": {"name": "taxonomy-components-test", "version": "1"},
        "dimensions": {"sample": AXIS} if multi else {},
        "artifacts": artifacts,
    }
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    return RenderContext(
        store=ArtifactStore.from_manifest_file(path),
        icons=IconLibrary((IconSource.for_plugin("core", "workflow_coda.core"),)),
    )


def component(component_id: str) -> Any:
    return next(item for item in get_plugin().components if item.id == component_id)


def render(
    ctx: RenderContext,
    component_id: str = TABLE,
    **extra: Any,
) -> Any:
    return component(component_id).render(
        ctx,
        PlacementInfo(title="Ignored placement title"),
        {"artifact": TYPE, **extra},
    )


def test_registration_and_assets() -> None:
    registered = tuple(
        item for item in get_plugin().components if item.id in {TABLE, SUNBURST, MULTI}
    )

    assert registered == TAXONOMY_COMPONENTS
    assert [item.id for item in registered] == [TABLE, SUNBURST, MULTI]
    assert all(item.chrome is ComponentChrome.CARD for item in registered)

    assert component(TABLE).css == BIO_TABLE_CSS
    assert component(TABLE).js == BIO_TABLE_JS
    assert _TABLE.css is not None
    assert _TABLE.css in BIO_TABLE_CSS
    assert _TABLE.js is not None
    assert _TABLE.js in BIO_TABLE_JS

    for component_id in (SUNBURST, MULTI):
        assert component(component_id).css == BIO_CSS
        assert component(component_id).js is None

    formats = {item.format for item in get_plugin().artifact_verifiers}
    assert {"bio.taxonomy_abundance", "bio.taxonomy_nodes"} <= formats


def test_table_preserves_sources_zero_missingness_and_escaped_caption(
    tmp_path: Path,
) -> None:
    ctx = context(
        tmp_path,
        {
            "single": compact(
                "001.20\tBacteria\tAlpha <taxon>\t010.50\n"
                "f2\tBacteria\tBeta\t\n"
                "f3\tBacteria\tGamma\t0\n"
            )
        },
    )
    result = render(ctx, caption="<caption>&")

    assert result.status is ComponentStatus.OK
    assert result.html is not None
    page = result.html

    assert "Ignored placement title" not in page
    assert "Alpha &lt;taxon&gt;" in page
    assert "&lt;caption&gt;&amp;" in page
    assert page.count("&lt;caption&gt;&amp;") == 1
    assert page.count("<table") == 2
    assert "Complete reported observations and source details" in page
    assert "Explicitly unavailable" in page
    assert 'data-raw="010.50"' in page
    assert 'data-raw="001.20"' in page
    assert 'data-key="Source abundance text" data-type="text"' in page
    assert 'data-key="Feature ID" data-type="text"' in page
    assert 'data-raw="0.0"' in page
    assert "Unavailable values are not zero." in page
    assert "Values are not normalized." in page
    assert "data-coda-figure-theme" not in page


def test_table_rounding_does_not_change_source_literals(tmp_path: Path) -> None:
    ctx = context(
        tmp_path,
        {"single": compact("001.20\tBacteria\tAlpha\t10.5678\n")},
    )
    result = render(ctx, round_digits=2)

    assert result.html is not None
    page = result.html
    assert ">10.57</span>" in page
    assert 'data-raw="10.5678"' in page
    assert ">001.20</span>" in page
    assert 'data-key="Source abundance text" data-type="text"' in page
    assert ">10.5678</span>" in page


def test_table_limits_apply_to_both_tables_without_truncating_source(
    tmp_path: Path,
) -> None:
    ctx = context(
        tmp_path,
        {
            "single": compact(
                "f1\tBacteria\tAlpha\t10\n"
                "f2\tBacteria\tBeta\t20\n"
                "f3\tBacteria\tGamma\t30\n"
            )
        },
    )
    result = render(ctx, max_visible_rows=1, copy_rows="visible")

    assert result.html is not None
    page = result.html
    assert page.count('data-max-visible-rows="1"') == 2
    assert page.count('data-copy-rows="visible"') == 2
    assert all(label in page for label in ("Alpha", "Beta", "Gamma"))
    assert all(f'data-raw="{feature}"' in page for feature in ("f1", "f2", "f3"))


def test_table_defaults_use_unrestricted_core_policy(tmp_path: Path) -> None:
    ctx = context(tmp_path, {"single": compact("f1\tBacteria\tAlpha\t10\n")})
    result = render(ctx)

    assert result.html is not None
    assert result.html.count('data-copy-rows="all"') == 2
    assert "data-max-visible-rows" not in result.html
    assert 'class="coda-table__controls"' in result.html
    assert "coda-table__sort-icon" in result.html


def test_missing_numeric_cells_have_no_magnitude_decoration(tmp_path: Path) -> None:
    ctx = context(
        tmp_path,
        {"single": compact("f1\tBacteria\tAlpha\t10\nf2\tBacteria\tBeta\t\n")},
    )
    result = render(ctx)

    assert result.html is not None
    cells = re.findall(
        r'<td data-raw="Unavailable"[^>]*>',
        result.html,
    )
    assert cells
    assert all('data-missing="true"' in cell for cell in cells)
    assert all("coda-table__decorated" not in cell for cell in cells)
    assert "--coda-table-color: var(--coda-series-1);" in result.html


def test_explicit_source_constraints_remain_separate_rows(tmp_path: Path) -> None:
    ctx = context(
        tmp_path,
        {
            "single": explicit(
                "r\t\troot\t\tRoot\t60\tclade\n"
                "r\t\troot\t\tRoot\t20\tdirect\n"
                "a\tr\ttaxon\tgenus\tAlpha\t40\tdirect\n"
            )
        },
        fmt="bio.taxonomy_nodes",
    )
    result = render(ctx)

    assert result.html is not None
    page = result.html
    assert 'data-raw="clade"' in page
    assert 'data-raw="direct"' in page
    assert "Reported direct and clade observations are separate constraints." in page
    assert "must not be summed across this detail table." in page


def test_single_and_multi_tables_share_data_columns(tmp_path: Path) -> None:
    text = compact("f1\tBacteria\tAlpha\t10\n")
    single = render(context(tmp_path, {"single": text}))
    multi = render(
        context(tmp_path, {"a": text, "b": text}, multi=True),
        artifact=f"{TYPE}.{{sample}}",
        dimension="sample",
    )

    assert single.html is not None
    assert multi.html is not None
    single_keys = re.findall(r'<th\b[^>]*data-key="([^"]+)"', single.html)
    multi_keys = re.findall(r'<th\b[^>]*data-key="([^"]+)"', multi.html)

    assert single_keys
    assert [key for key in multi_keys if key != "sample"] == single_keys
    assert multi_keys.count("sample") == 2
    assert "Included 2 of 3 selected profiles." in multi.html
    assert all(binding["value"] in multi.html for binding in AXIS)


@pytest.mark.parametrize("component_id", [TABLE, SUNBURST])
def test_empty_profile_renders_without_plotly(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    component_id: str,
) -> None:
    ctx = context(tmp_path, {"single": compact()})
    monkeypatch.setitem(sys.modules, "plotly", None)
    result = render(ctx, component_id)

    assert result.status is ComponentStatus.OK
    assert result.html is not None
    assert "This profile contains no abundance observations." in result.html
    assert "data-coda-figure-theme" not in result.html


def test_zero_profile_sunburst_has_notice_not_figure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx = context(tmp_path, {"single": compact("f1\tBacteria\tAlpha\t0\n")})
    monkeypatch.setitem(sys.modules, "plotly", None)
    result = render(ctx, SUNBURST)

    assert result.status is ComponentStatus.OK
    assert result.html is not None
    assert "no positive direct abundance" in result.html
    assert "data-coda-figure-theme" not in result.html


def test_incomplete_sunburst_directs_reader_to_table(tmp_path: Path) -> None:
    ctx = context(tmp_path, {"single": compact("f1\tBacteria\tAlpha\t\n")})
    result = render(ctx, SUNBURST)

    assert result.status is ComponentStatus.UNAVAILABLE
    assert result.message is not None
    assert "complete sunburst cannot be established" in result.message
    assert TABLE in result.message


@pytest.mark.parametrize(
    "extra",
    [
        {"artifact": None},
        {"artifact": 3},
        {"artifact": "  "},
        {"caption": None},
        {"caption": "  "},
        {"include_table": True},
        {"unexpected": True},
        {"max_visible_rows": True},
        {"max_visible_rows": 0},
        {"copy_rows": "VISIBLE"},
        {"round_digits": True},
        {"round_digits": -1},
    ],
)
def test_table_parameter_errors_precede_artifact_access(
    tmp_path: Path,
    extra: dict[str, Any],
) -> None:
    ctx = context(tmp_path, {"single": "not taxonomy"}, status="failed")

    with pytest.raises(ValueError, match=TABLE):
        render(ctx, **extra)


@pytest.mark.parametrize(
    "extra",
    [
        {"color_rank": None},
        {"color_rank": 3},
        {"color_rank": "  "},
        {"artifact": f"{TYPE}.{{sample}}"},
        {"dimension": "sample"},
    ],
)
def test_sunburst_parameter_errors_precede_artifact_access(
    tmp_path: Path,
    extra: dict[str, Any],
) -> None:
    ctx = context(tmp_path, {"single": "not taxonomy"}, status="failed")

    with pytest.raises(ValueError, match=SUNBURST):
        render(ctx, SUNBURST, **extra)


def test_table_placeholders_require_dimension(tmp_path: Path) -> None:
    ctx = context(tmp_path, {})
    with pytest.raises(ValueError, match="placeholders require dimension"):
        render(ctx, artifact=f"{TYPE}.{{sample}}")


@pytest.mark.parametrize("component_id", [TABLE, SUNBURST])
def test_missing_and_failed_artifacts_are_unavailable(
    tmp_path: Path,
    component_id: str,
) -> None:
    missing = render(context(tmp_path, {}), component_id)
    failed = render(
        context(tmp_path, {"single": "not taxonomy"}, status="failed"),
        component_id,
    )

    assert missing.status is ComponentStatus.UNAVAILABLE
    assert failed.status is ComponentStatus.UNAVAILABLE


def test_wrong_format_is_not_parse_failure(tmp_path: Path) -> None:
    ctx = context(tmp_path, {"single": "not taxonomy"}, fmt="txt")

    with pytest.raises(ValueError, match="expected 'bio.taxonomy_abundance'"):
        render(ctx)


def test_parse_failure_retains_artifact_identity_and_cause(tmp_path: Path) -> None:
    ctx = context(tmp_path, {"single": "not taxonomy"})

    with pytest.raises(ArtifactReadError, match="taxonomy-single") as caught:
        render(ctx)

    assert caught.value.__cause__ is not None


def test_invalid_color_rank_is_rejected_after_profile_loading(tmp_path: Path) -> None:
    ctx = context(tmp_path, {"single": compact("f1\tBacteria\tAlpha\t10\n")})

    with pytest.raises(ValueError, match="not declared"):
        render(ctx, SUNBURST, color_rank="species")
