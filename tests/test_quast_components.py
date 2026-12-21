"""QUAST registration, parameter validation, and rendering outcomes."""

from types import SimpleNamespace
from typing import cast
from unittest.mock import Mock

import pytest
from workflow_coda.artifact_store import JsonValue
from workflow_coda.components import PlacementInfo, ReportComponent
from workflow_coda.context import RenderContext
from workflow_coda.errors import ArtifactReadError

from coda_bio_plugin.plugin import get_plugin
from coda_bio_plugin.quast import rendering
from coda_bio_plugin.quast.components import QUAST_COMPONENTS
from coda_bio_plugin.quast.parser import QuastParseError
from coda_bio_plugin.shared.component_assets import BIO_TABLE_CSS, BIO_TABLE_JS
from coda_bio_plugin.shared.rendering import TablePolicy

EXPECTED_IDS = {
    "bio.quast_assembly_statistics",
    "bio.quast_contiguity",
    "bio.quast_alignment",
    "bio.quast_misassemblies",
    "bio.quast_unaligned",
    "bio.quast_mismatches",
    "bio.quast_reference_heatmap",
}


def make_context(
    text: str = "Assembly\tA\n# contigs\t10\n",
    format_: str = "bio.quast_report",
) -> tuple[RenderContext, Mock]:
    artifact = SimpleNamespace(
        declaration=SimpleNamespace(id="demo", format=format_),
        read_text=Mock(return_value=text),
    )
    store = Mock()
    store.require.return_value = artifact
    context = cast(RenderContext, SimpleNamespace(store=store))
    return context, store


def placement() -> PlacementInfo:
    # These renderers do not inspect placement metadata.
    return cast(PlacementInfo, None)


def test_component_roster_and_assets() -> None:
    assert {component.id for component in QUAST_COMPONENTS} == EXPECTED_IDS
    assert len(QUAST_COMPONENTS) == len(EXPECTED_IDS)

    for component in QUAST_COMPONENTS:
        assert component.css == BIO_TABLE_CSS
        assert component.css is not None
        assert ".coda-table__decoration" in component.css
        assert "coda-bio-quast__cell" not in component.css
        assert component.js == BIO_TABLE_JS


def test_plugin_registers_all_quast_components_and_verifiers() -> None:
    plugin = get_plugin()
    registered = {
        component.id
        for component in plugin.components
        if component.id.startswith("bio.quast_")
    }
    assert registered == EXPECTED_IDS
    assert {
        verifier.format
        for verifier in plugin.artifact_verifiers
        if verifier.format.startswith("bio.quast_")
    } == {
        "bio.quast_report",
        "bio.quast_misassemblies_report",
        "bio.quast_unaligned_report",
        "bio.quast_summary",
    }


@pytest.mark.parametrize("component", QUAST_COMPONENTS, ids=lambda item: item.id)
def test_parameter_validation_precedes_store_access(
    component: ReportComponent,
) -> None:
    context, store = make_context()
    with pytest.raises(ValueError):
        component.render(
            context,
            placement(),
            {"artifact": "org.example.quast", "unsupported": True},
        )
    store.require.assert_not_called()


@pytest.mark.parametrize("component", QUAST_COMPONENTS, ids=lambda item: item.id)
def test_artifact_parameter_is_required(component: ReportComponent) -> None:
    context, store = make_context()
    with pytest.raises(ValueError, match="artifact"):
        component.render(context, placement(), {})
    store.require.assert_not_called()


@pytest.mark.parametrize("metric", [None, "", "NGA50", "unknown", 1, True])
def test_heatmap_metric_validation_precedes_store_access(metric: JsonValue) -> None:
    context, store = make_context()
    with pytest.raises(ValueError, match="metric"):
        rendering.render_reference_heatmap(
            context,
            placement(),
            {"artifact": "org.example.summary", "metric": metric},
        )
    store.require.assert_not_called()


def test_read_report_resolves_explicit_type() -> None:
    context, store = make_context()
    report = rendering.read_report(
        context,
        "bio.quast_assembly_statistics",
        "org.example.custom.report",
        accepted_formats=frozenset({"bio.quast_report"}),
    )
    store.require.assert_called_once_with("org.example.custom.report")
    assert report.rows[0].cells[0].value == 10


def test_wrong_report_format_is_configuration_error() -> None:
    context, _store = make_context(format_="bio.fastqc")
    with pytest.raises(ValueError, match="expected one of"):
        rendering.read_report(
            context,
            "bio.quast_assembly_statistics",
            "org.example.quast",
            accepted_formats=frozenset({"bio.quast_report"}),
        )


def test_malformed_report_preserves_parser_cause() -> None:
    context, _store = make_context("Assembly\tA\n# contigs\t-1\n")
    with pytest.raises(ArtifactReadError, match="demo") as exc:
        rendering.read_report(
            context,
            "bio.quast_assembly_statistics",
            "org.example.quast",
            accepted_formats=frozenset({"bio.quast_report"}),
        )
    assert isinstance(exc.value.__cause__, QuastParseError)


def test_all_unavailable_report_renders_notice_and_caption(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    context, _store = make_context("Assembly\tA\nNGA50\t-\n")
    monkeypatch.setattr(
        rendering,
        "report_table_html",
        lambda *args, **kwargs: "<table></table>",
    )
    result = rendering.render_report_table(
        context,
        {"artifact": "org.example.quast", "caption": "<demo & caption>"},
        component_id="bio.quast_contiguity",
        accepted_formats=frozenset({"bio.quast_report"}),
        selector=lambda label: label == "NGA50",
        explanation="Reported contiguity.",
    )
    assert result.html is not None
    assert "No numeric values were reported" in result.html
    assert "&lt;demo &amp; caption&gt;" in result.html
    assert "<demo & caption>" not in result.html


def test_absent_supported_rows_do_not_render_table(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    context, _store = make_context()
    table = Mock()
    monkeypatch.setattr(rendering, "report_table_html", table)
    result = rendering.render_report_table(
        context,
        {"artifact": "org.example.quast"},
        component_id="bio.quast_alignment",
        accepted_formats=frozenset({"bio.quast_report"}),
        selector=lambda label: label == "Genome fraction (%)",
        explanation="Reference coverage.",
    )
    table.assert_not_called()
    assert result.html is None


def test_all_unavailable_heatmap_renders_without_plotting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    context, store = make_context(
        "Assemblies\tA\tB\nReference\t-\t-\n",
        "bio.quast_summary",
    )
    monkeypatch.setattr(
        rendering,
        "summary_table_html",
        lambda *args, **kwargs: "<table></table>",
    )
    result = rendering.render_reference_heatmap(
        context,
        placement(),
        {"artifact": "org.example.summary", "metric": "nga50"},
    )
    store.require.assert_called_once_with("org.example.summary")
    assert result.html is not None
    assert "NGA50 (bp)" in result.html
    assert "No numeric values were reported for this metric" in result.html


def test_heatmap_wrong_format() -> None:
    context, _store = make_context()
    with pytest.raises(ValueError, match="bio.quast_summary"):
        rendering.render_reference_heatmap(
            context,
            placement(),
            {"artifact": "org.example.summary", "metric": "nga50"},
        )


def test_heatmap_malformed_data_preserves_cause() -> None:
    context, _store = make_context(
        "Assemblies\tA\nReference\t101\n",
        "bio.quast_summary",
    )
    with pytest.raises(ArtifactReadError) as exc:
        rendering.render_reference_heatmap(
            context,
            placement(),
            {"artifact": "org.example.summary", "metric": "genome_fraction"},
        )
    assert isinstance(exc.value.__cause__, QuastParseError)


@pytest.mark.parametrize("component", QUAST_COMPONENTS, ids=lambda item: item.id)
@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("max_visible_rows", None),
        ("max_visible_rows", True),
        ("max_visible_rows", False),
        ("max_visible_rows", 0),
        ("max_visible_rows", -1),
        ("max_visible_rows", 1.5),
        ("max_visible_rows", "12"),
        ("copy_rows", None),
        ("copy_rows", True),
        ("copy_rows", "ALL"),
        ("copy_rows", "invalid"),
        ("copy_rows", []),
        ("round_digits", True),
        ("round_digits", False),
        ("round_digits", -1),
        ("round_digits", 2.5),
        ("round_digits", "2"),
    ],
)
def test_invalid_table_policy_precedes_store_access(
    component: ReportComponent,
    name: str,
    value: JsonValue,
) -> None:
    context, store = make_context()
    parameters: dict[str, JsonValue] = {
        "artifact": "org.example.quast",
        "metric": "nga50",
        name: value,
    }
    if component.id != "bio.quast_reference_heatmap":
        del parameters["metric"]

    with pytest.raises(ValueError, match=name):
        component.render(context, placement(), parameters)
    store.require.assert_not_called()


@pytest.mark.parametrize("component", QUAST_COMPONENTS, ids=lambda item: item.id)
def test_table_policy_reaches_builder(
    component: ReportComponent,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    summary = component.id == "bio.quast_reference_heatmap"
    context, _store = make_context(
        (
            "Assemblies\tA\nReference\t-\n"
            if summary
            else (
                "Assembly\tA\n"
                "# contigs\t10\n"
                "N50\t100\n"
                "Genome fraction (%)\t50\n"
                "# misassemblies\t1\n"
                "# unaligned contigs\t1 + 2 part\n"
                "# mismatches per 100 kbp\t10\n"
            )
        ),
        "bio.quast_summary" if summary else "bio.quast_report",
    )
    builder = Mock(return_value="<table></table>")
    monkeypatch.setattr(
        rendering,
        "summary_table_html" if summary else "report_table_html",
        builder,
    )
    parameters: dict[str, JsonValue] = {
        "artifact": "org.example.quast",
        "max_visible_rows": 2,
        "copy_rows": "visible",
    }
    if summary:
        parameters["metric"] = "nga50"

    result = component.render(context, placement(), parameters)

    assert result.html is not None
    builder.assert_called_once()
    assert builder.call_args.kwargs["policy"] == TablePolicy(
        max_visible_rows=2,
        copy_rows="visible",
    )
