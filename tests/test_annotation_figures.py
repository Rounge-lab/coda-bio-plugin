"""Directional feature parts and presentation-only theme bindings."""

from Bio.Seq import Seq
from Bio.SeqFeature import CompoundLocation, SeqFeature, SimpleLocation
from Bio.SeqRecord import SeqRecord
from workflow_coda.theme import DEFAULT_THEME_PAIR

from coda_bio_plugin.annotation.figures import build_linear_annotation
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
    assert len(traces) == 3
    assert len(traces[0]["x"]) == 5  # Nonterminal rectangle.
    assert len(traces[1]["x"]) == 6  # Terminal forward arrow.
    assert len(traces[2]["x"]) == 6  # Reverse arrow.
    assert "&lt;capsid&gt;" in traces[0]["hovertemplate"]
    assert "<capsid>" not in traces[0]["hovertemplate"]
    assert "2 drawable source features" in description
    assert [trace["showlegend"] for trace in traces] == [True, False, True]

    for style in (binding.light, binding.dark):
        assert len(style.traces) == len(traces)
        assert "xaxis.range" not in style.layout
        assert "yaxis.range" not in style.layout
        for update in style.traces:
            assert set(update) == {"fillcolor", "line.color"}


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
