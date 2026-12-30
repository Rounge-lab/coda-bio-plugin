"""Annotation view configuration and exact record selection."""

import pytest
from Bio.Seq import Seq
from Bio.SeqRecord import SeqRecord
from workflow_coda.artifact_store import JsonValue

from coda_bio_plugin.annotation.model import (
    AnnotatedRecord,
    AnnotationCollection,
)
from coda_bio_plugin.annotation.parameters import (
    parse_annotation_parameters,
    select_records,
)


def collection() -> AnnotationCollection:
    return AnnotationCollection(
        tuple(
            AnnotatedRecord(
                index,
                SeqRecord(Seq("AAA"), id=identity),
                (),
            )
            for index, identity in enumerate(("001", "002"), start=1)
        )
    )


def test_plot_defaults() -> None:
    spec = parse_annotation_parameters(
        "bio.genome_annotation",
        {"artifact": "org.example.annotations"},
        view="plot",
    )
    assert spec.feature_types == ("CDS", "tRNA", "rRNA")
    assert spec.group_by == "type"
    assert spec.record_id is None


@pytest.mark.parametrize(
    "extra",
    [
        {"include_table": True},
        {"max_visible_rows": 10},
        {"layout": "radial"},
        {"group_by": "product"},
        {"group_by": "qualifier:"},
        {"feature_types": "CDS"},
        {"feature_types": ["CDS", "CDS"]},
        {"record_id": ""},
        {"dimension": "sample"},
        {"axis": [{"value": "A", "token": "a"}]},
    ],
)
def test_invalid_plot_parameters(extra: dict[str, JsonValue]) -> None:
    with pytest.raises(ValueError):
        parse_annotation_parameters(
            "bio.genome_annotation",
            {"artifact": "org.example.annotations", **extra},
            view="plot",
        )


def test_table_policy_and_record_selection_parameters() -> None:
    spec = parse_annotation_parameters(
        "bio.annotation_table",
        {
            "artifact": "org.example.annotations",
            "record_id": "001",
            "max_visible_rows": 5,
            "copy_rows": "visible",
        },
        view="table",
    )
    assert spec.record_id == "001"
    assert spec.policy.max_visible_rows == 5
    assert spec.policy.copy_rows == "visible"


def test_multiple_records_require_plot_selection() -> None:
    with pytest.raises(ValueError, match="explicit 'record_id'"):
        select_records(
            collection(),
            None,
            component_id="bio.genome_annotation",
            require_single=True,
        )


def test_table_can_select_all_records() -> None:
    records = select_records(
        collection(),
        None,
        component_id="bio.annotation_table",
        require_single=False,
    )
    assert [record.id for record in records] == ["001", "002"]


def test_selection_is_exact() -> None:
    records = select_records(
        collection(),
        "001",
        component_id="bio.genome_annotation",
        require_single=True,
    )
    assert records[0].id == "001"
    with pytest.raises(ValueError, match="available record IDs"):
        select_records(
            collection(),
            "1",
            component_id="bio.genome_annotation",
            require_single=True,
        )


@pytest.mark.parametrize("value", [None, True, 0, -1, 1.5, "1000"])
def test_invalid_tick_step(value: JsonValue) -> None:
    with pytest.raises(ValueError, match="tick_step"):
        parse_annotation_parameters(
            "bio.genome_annotation",
            {"artifact": "org.example.annotations", "tick_step": value},
            view="plot",
        )


def test_tick_step_parameter() -> None:
    spec = parse_annotation_parameters(
        "bio.genome_annotation",
        {"artifact": "org.example.annotations", "tick_step": 1000},
        view="plot",
    )
    assert spec.tick_step == 1000


def test_circular_layout_parameter() -> None:
    spec = parse_annotation_parameters(
        "bio.genome_annotation",
        {
            "artifact": "org.example.annotations",
            "layout": "circular",
        },
        view="plot",
    )
    assert spec.layout == "circular"


def test_default_layout_is_linear() -> None:
    spec = parse_annotation_parameters(
        "bio.genome_annotation",
        {"artifact": "org.example.annotations"},
        view="plot",
    )
    assert spec.layout == "linear"


def test_table_axis_requires_dimension() -> None:
    with pytest.raises(ValueError):
        parse_annotation_parameters(
            "bio.annotation_table",
            {
                "artifact": "org.example.annotations",
                "axis": [{"value": "A", "token": "a"}],
            },
            view="table",
        )


def test_dimension_table_shape_accepts_record_selection() -> None:
    spec = parse_annotation_parameters(
        "bio.annotation_table",
        {
            "artifact": "org.example.annotations.{sample}",
            "dimension": "sample",
            "record_id": "shared.1",
            "max_visible_rows": 5,
        },
        view="table",
        multi=True,
    )
    assert spec.record_id == "shared.1"
    assert spec.policy.max_visible_rows == 5
