"""Directional feature parts and presentation-only theme bindings."""

import pytest
from Bio.Seq import Seq
from Bio.SeqFeature import CompoundLocation, SeqFeature, SimpleLocation
from Bio.SeqRecord import SeqRecord
from workflow_coda.theme import DEFAULT_THEME_PAIR

from coda_bio_plugin.annotation.figures import (
    build_circular_annotation,
    build_linear_annotation,
    circular_ticks,
    genomic_ticks,
)
from coda_bio_plugin.annotation.grouping import feature_group
from coda_bio_plugin.annotation.layout import build_linear_layout
from coda_bio_plugin.annotation.model import (
    AnnotatedFeature,
    AnnotatedRecord,
)


def record() -> AnnotatedRecord:
    features = (
        AnnotatedFeature(
            1,
            SeqFeature(
                CompoundLocation(
                    [
                        SimpleLocation(90, 100, strand=1),
                        SimpleLocation(0, 10, strand=1),
                    ]
                ),
                type="CDS",
                qualifiers={"product": ["<capsid>"]},
            ),
        ),
        AnnotatedFeature(
            2,
            SeqFeature(SimpleLocation(20, 30, strand=-1), type="tRNA"),
        ),
    )
    return AnnotatedRecord(
        1,
        SeqRecord(Seq("A" * 100), id="demo.1"),
        features,
    )


def test_compound_feature_has_one_terminal_arrow() -> None:
    source = record()
    layout = build_linear_layout(source.features)
    figure, description, binding = build_linear_annotation(
        DEFAULT_THEME_PAIR,
        source,
        source.features,
        layout,
        group_by="type",
    )
    traces = figure.to_plotly_json()["data"]
    polygons = [trace for trace in traces if trace.get("fill") == "toself"]
    labels = [trace for trace in traces if trace.get("mode") == "text"]

    assert len(polygons) == 3
    assert len(labels) == 1
    assert list(labels[0]["text"]) == ["&lt;capsid&gt;"]

    assert len(polygons[0]["x"]) == 5  # Nonterminal rectangle.
    assert len(polygons[1]["x"]) == 6  # Terminal forward arrow.
    assert len(polygons[2]["x"]) == 6  # Reverse arrow.

    assert "&lt;capsid&gt;" in polygons[0]["hovertext"]
    assert "<capsid>" not in polygons[0]["hovertext"]
    assert "2 drawable source features" in description
    assert [trace["showlegend"] for trace in polygons] == [
        True,
        False,
        True,
    ]

    for style in (binding.light, binding.dark):
        assert len(style.traces) == len(traces)
        assert "xaxis.range" not in style.layout
        assert "yaxis.range" not in style.layout
        for update in style.traces:
            assert set(update) == {
                "fillcolor",
                "line.color",
                "textfont.color",
            }


def test_missing_qualifier_does_not_collide_with_literal_label() -> None:
    missing = AnnotatedFeature(
        1,
        SeqFeature(SimpleLocation(0, 10), type="CDS"),
    )
    supplied = AnnotatedFeature(
        2,
        SeqFeature(
            SimpleLocation(10, 20),
            type="CDS",
            qualifiers={"function": ["Not supplied"]},
        ),
    )
    first = feature_group(missing, "qualifier:function")
    second = feature_group(supplied, "qualifier:function")
    assert first.label == second.label
    assert first.key != second.key
    assert first.missing
    assert not second.missing


def test_arrow_label_range_slider_and_muted_group() -> None:
    feature = AnnotatedFeature(
        1,
        SeqFeature(
            SimpleLocation(10, 90, strand=1),
            type="CDS",
            qualifiers={"gene": ["demoGene"]},
        ),
    )
    source = AnnotatedRecord(
        1,
        SeqRecord(Seq("A" * 100), id="label-demo.1"),
        (feature,),
    )
    figure, _, binding = build_linear_annotation(
        DEFAULT_THEME_PAIR,
        source,
        source.features,
        build_linear_layout(source.features),
        group_by="qualifier:function",
    )
    payload = figure.to_plotly_json()
    traces = payload["data"]

    assert len(traces) == 2
    assert traces[0]["fillcolor"] == DEFAULT_THEME_PAIR.light.colors["muted"]
    assert traces[1]["mode"] == "text"
    assert list(traces[1]["text"]) == ["demoGene"]
    assert traces[0]["legendgroup"] == traces[1]["legendgroup"]
    assert traces[1]["showlegend"] is False

    axis = payload["layout"]["xaxis"]
    assert axis["fixedrange"] is False
    assert axis["rangeslider"]["visible"] is True

    for theme, style in (
        (DEFAULT_THEME_PAIR.light, binding.light),
        (DEFAULT_THEME_PAIR.dark, binding.dark),
    ):
        assert len(style.traces) == 2
        assert style.traces[0]["fillcolor"] == theme.colors["muted"]
        assert style.traces[1]["textfont.color"] == theme.text_on(theme.colors["muted"])
        assert "xaxis.rangeslider.range" not in style.layout
        assert "xaxis.range" not in style.layout


def test_configured_genomic_ticks() -> None:
    positions, labels = genomic_ticks(12000, 3000)
    assert labels == ("1", "3000", "6000", "9000", "12000")
    assert positions == (0.5, 2999.5, 5999.5, 8999.5, 11999.5)


def test_tick_interval_larger_than_record() -> None:
    positions, labels = genomic_ticks(100, 1000)
    assert labels == ("1", "100")
    assert positions == (0.5, 99.5)


def test_excessive_ticks_are_rejected() -> None:
    with pytest.raises(ValueError, match="choose a larger interval"):
        genomic_ticks(100000, 1)


def test_tick_limit_includes_endpoints() -> None:
    _, labels = genomic_ticks(9990, 10)
    assert len(labels) == 1000

    with pytest.raises(ValueError, match="choose a larger interval"):
        genomic_ticks(10000, 10)


def test_configured_ticks_reach_plotly_axis() -> None:
    source = record()
    figure, _, _ = build_linear_annotation(
        DEFAULT_THEME_PAIR,
        source,
        source.features,
        build_linear_layout(source.features),
        group_by="type",
        tick_step=25,
    )
    axis = figure.to_plotly_json()["layout"]["xaxis"]

    assert list(axis["ticktext"]) == ["1", "25", "50", "75", "100"]
    assert list(axis["tickvals"]) == [0.5, 24.5, 49.5, 74.5, 99.5]


def test_circular_figure_retains_compound_parts() -> None:
    source = record()
    figure, description, binding = build_circular_annotation(
        DEFAULT_THEME_PAIR,
        source,
        source.features,
        build_linear_layout(source.features),
        group_by="type",
        tick_step=25,
    )
    payload = figure.to_plotly_json()
    traces = payload["data"]
    polygons = [trace for trace in traces if trace.get("fill") == "toself"]

    assert len(polygons) == 3
    assert [trace["showlegend"] for trace in polygons] == [True, False, True]
    assert polygons[0]["legendgroup"] == polygons[1]["legendgroup"]
    assert all(len(trace["x"]) > 5 for trace in polygons)
    assert "&lt;capsid&gt;" in polygons[0]["hovertext"]

    assert payload["layout"]["xaxis"]["visible"] is False
    assert payload["layout"]["xaxis"]["rangeslider"]["visible"] is False
    assert payload["layout"]["yaxis"]["scaleanchor"] == "x"
    assert payload["layout"]["yaxis"]["scaleratio"] == 1
    assert "2 drawable source features" in description
    assert "clockwise" in description

    for theme, style in (
        (DEFAULT_THEME_PAIR.light, binding.light),
        (DEFAULT_THEME_PAIR.dark, binding.dark),
    ):
        assert len(style.traces) == len(traces)
        assert style.traces[0]["line.color"] == theme.colors["border"]
        assert style.traces[2]["textfont.color"] == theme.colors["muted"]
        assert "xaxis.range" not in style.layout
        assert "yaxis.range" not in style.layout


def test_circular_ticks_do_not_duplicate_origin_labels() -> None:
    positions, labels = circular_ticks(12000, 3000)
    assert labels == ("1", "3000", "6000", "9000")
    assert positions == (0.5, 2999.5, 5999.5, 8999.5)


def test_circular_missing_group_uses_muted_color() -> None:
    source = record()
    figure, _, binding = build_circular_annotation(
        DEFAULT_THEME_PAIR,
        source,
        source.features,
        build_linear_layout(source.features),
        group_by="qualifier:function",
    )
    traces = figure.to_plotly_json()["data"]
    polygon_indices = [
        index for index, trace in enumerate(traces) if trace.get("fill") == "toself"
    ]

    assert len(polygon_indices) == 3
    for index in polygon_indices:
        assert traces[index]["fillcolor"] == DEFAULT_THEME_PAIR.light.colors["muted"]
        assert (
            binding.dark.traces[index]["fillcolor"]
            == (DEFAULT_THEME_PAIR.dark.colors["muted"])
        )


@pytest.mark.parametrize("circular", [False, True])
def test_feature_hover_configuration(circular: bool) -> None:
    source = record()
    builder = build_circular_annotation if circular else build_linear_annotation
    figure, _, _ = builder(
        DEFAULT_THEME_PAIR,
        source,
        source.features,
        build_linear_layout(source.features),
        group_by="type",
    )
    payload = figure.to_plotly_json()
    traces = payload["data"]
    polygons = [trace for trace in traces if trace.get("fill") == "toself"]

    assert payload["layout"]["hovermode"] == "closest"
    assert payload["layout"]["dragmode"] == "pan"

    for polygon in polygons:
        assert polygon["hoveron"] == "fills"
        assert polygon["hoverinfo"] == "text"
        assert "Record:" in polygon["hovertext"]
        assert "Feature length:" in polygon["hovertext"]
        assert "hovertemplate" not in polygon

    feature_labels = [
        trace
        for trace in traces
        if trace.get("mode") == "text" and "legendgroup" in trace
    ]
    for label in feature_labels:
        assert label["hovertemplate"] == "%{hovertext}<extra></extra>"
        assert "Record:" in label["hovertext"][0]
        assert "hoverinfo" not in label
