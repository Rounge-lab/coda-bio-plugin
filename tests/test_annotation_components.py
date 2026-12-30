"""Annotation component registration, loading, and rendering boundaries."""

from io import StringIO
from types import SimpleNamespace
from typing import cast
from unittest.mock import Mock

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import SeqFeature, SimpleLocation
from Bio.SeqRecord import SeqRecord
from workflow_coda.artifact_store import JsonValue
from workflow_coda.components import PlacementInfo, ReportComponent
from workflow_coda.context import RenderContext
from workflow_coda.errors import ArtifactReadError
from workflow_coda.theme import DEFAULT_THEME_PAIR

from coda_bio_plugin.annotation import components
from coda_bio_plugin.annotation.components import ANNOTATION_COMPONENTS
from coda_bio_plugin.annotation.locations import format_location
from coda_bio_plugin.annotation.model import AnnotatedFeature
from coda_bio_plugin.annotation.validation import GenbankParseError
from coda_bio_plugin.plugin import get_plugin


def genbank(*, record_id: str = "001.1", features: bool = True) -> str:
    record = SeqRecord(Seq("A" * 100), id=record_id, name="demo")
    record.annotations["molecule_type"] = "DNA"
    if features:
        record.features = [
            SeqFeature(
                SimpleLocation(10, 20, strand=1),
                type="CDS",
                qualifiers={"product": ["<capsid>"], "pseudo": [""]},
            )
        ]
    output = StringIO()
    SeqIO.write(record, output, "genbank")
    return output.getvalue()


def context(
    text: str,
    *,
    format_name: str = "bio.genbank",
) -> tuple[RenderContext, Mock]:
    store = Mock()
    store.require.return_value = SimpleNamespace(
        declaration=SimpleNamespace(id="demo", format=format_name),
        read_text=Mock(return_value=text),
    )
    return (
        cast(
            RenderContext,
            SimpleNamespace(
                store=store,
                theme=DEFAULT_THEME_PAIR,
                icons=SimpleNamespace(
                    load=lambda _name: SimpleNamespace(markup="<svg></svg>")
                ),
            ),
        ),
        store,
    )


def placement() -> PlacementInfo:
    return cast(PlacementInfo, None)


def test_plugin_registration() -> None:
    expected = {
        "bio.annotation_overview",
        "bio.annotation_table",
        "bio.genome_annotation",
    }
    assert {item.id for item in ANNOTATION_COMPONENTS} == expected
    plugin = get_plugin()
    assert expected <= {item.id for item in plugin.components}
    assert "bio.genbank" in {verifier.format for verifier in plugin.artifact_verifiers}


@pytest.mark.parametrize("item", ANNOTATION_COMPONENTS, ids=lambda item: item.id)
@pytest.mark.parametrize(
    "extra",
    [
        {"include_table": True},
        {"unsupported": True},
        {"round_digits": 2},
    ],
)
def test_invalid_parameters_precede_reads(
    item: ReportComponent,
    extra: dict[str, JsonValue],
) -> None:
    ctx, store = context("malformed")
    with pytest.raises(ValueError):
        item.render(ctx, placement(), {"artifact": "org.example.annotations", **extra})
    store.require.assert_not_called()


def test_wrong_format_is_not_unavailability() -> None:
    ctx, _store = context(genbank(), format_name="bio.fastqc")
    with pytest.raises(ValueError, match="expected 'bio.genbank'"):
        components.render_genome(
            ctx, placement(), {"artifact": "org.example.annotations"}
        )


def test_malformed_artifact_retains_parser_cause() -> None:
    ctx, _store = context("malformed")
    with pytest.raises(ArtifactReadError, match="demo") as caught:
        components.render_genome(
            ctx, placement(), {"artifact": "org.example.annotations"}
        )
    assert isinstance(caught.value.__cause__, GenbankParseError)


def test_multi_record_plot_requires_selection() -> None:
    ctx, _store = context(genbank(record_id="first.1") + genbank(record_id="second.1"))
    with pytest.raises(ValueError, match="explicit 'record_id'"):
        components.render_genome(
            ctx, placement(), {"artifact": "org.example.annotations"}
        )


def test_empty_plot_does_not_build_figure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx, _store = context(genbank(features=False))
    builder = Mock()
    monkeypatch.setattr(components, "build_linear_annotation", builder)
    result = components.render_genome(
        ctx,
        placement(),
        {"artifact": "org.example.annotations", "caption": "<example>"},
    )
    builder.assert_not_called()
    assert result.html is not None
    assert "No selected features" in result.html
    assert "&lt;example&gt;" in result.html


def test_overview_statistics(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx, _store = context(genbank())
    monkeypatch.setattr(
        components, "overview_table_html", lambda *args: "<table></table>"
    )
    monkeypatch.setattr(
        components, "overview_details_html", lambda *args: "<details></details>"
    )
    result = components.render_overview(
        ctx, placement(), {"artifact": "org.example.annotations"}
    )
    assert result.html is not None
    assert result.html.count('class="coda-bio__stat"') == 4
    assert "without deduplication" in result.html


def test_table_defaults_to_all_records(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx, _store = context(genbank(record_id="first.1") + genbank(record_id="second.1"))
    builder = Mock(return_value="<table></table>")
    monkeypatch.setattr(components, "feature_table_html", builder)
    components.render_table(ctx, placement(), {"artifact": "org.example.annotations"})
    records = builder.call_args.args[1]
    assert [record.id for record in records] == ["first.1", "second.1"]


def test_one_based_and_between_base_locations() -> None:
    ordinary = AnnotatedFeature(
        1, SeqFeature(SimpleLocation(10, 20, strand=-1), type="CDS")
    )
    between = AnnotatedFeature(
        2, SeqFeature(SimpleLocation(10, 10), type="misc_feature")
    )
    assert format_location(ordinary, 100) == "complement(11..20)"
    assert format_location(between, 100) == "10^11"


def test_circular_component_dispatch_and_topology_notice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx, _store = context(genbank())
    builder = Mock(
        return_value=(
            Mock(),
            "Circular presentation",
            Mock(),
        )
    )
    monkeypatch.setattr(components, "build_circular_annotation", builder)
    monkeypatch.setattr(
        components.RenderedComponent,
        "from_figure",
        Mock(return_value=components.RenderedComponent.from_html("<div>figure</div>")),
    )

    result = components.render_genome(
        ctx,
        placement(),
        {
            "artifact": "org.example.annotations",
            "layout": "circular",
            "tick_step": 25,
        },
    )

    builder.assert_called_once()
    assert builder.call_args.kwargs["tick_step"] == 25
    assert result.html is not None
    assert "does not establish circular topology" in result.html
    assert "clockwise" in result.html
