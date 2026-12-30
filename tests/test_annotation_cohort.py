"""Annotation concatenation preserves binding provenance and source IDs."""

from types import SimpleNamespace
from typing import cast
from unittest.mock import Mock

import pytest
from Bio.Seq import Seq
from Bio.SeqRecord import SeqRecord
from workflow_coda.context import RenderContext
from workflow_coda.errors import ArtifactUnavailableError
from workflow_coda.manifest.dimensions import DimensionValue

from coda_bio_plugin.annotation import cohort
from coda_bio_plugin.annotation.cohort import (
    SampleAnnotations,
    pooled_collection,
    selected_records,
)
from coda_bio_plugin.annotation.model import (
    AnnotatedRecord,
    AnnotationCollection,
)
from coda_bio_plugin.shared.multi_parameters import SampleAddress


def sample(
    value: str,
    *,
    record_id: str = "shared.1",
) -> SampleAnnotations:
    record = AnnotatedRecord(
        1,
        SeqRecord(Seq("AAA"), id=record_id),
        (),
    )
    return SampleAnnotations(
        SampleAddress(
            DimensionValue(value=value, token=value.lower()),
            f"org.example.annotations.{value.lower()}",
        ),
        AnnotationCollection((record,)),
        None,
    )


def test_pooling_preserves_duplicate_ids_and_local_indexes() -> None:
    samples = (sample("A"), sample("B"))
    collection, provenance = pooled_collection(samples, "sample")

    assert [record.id for record in collection.records] == [
        "shared.1",
        "shared.1",
    ]
    assert [record.source_index for record in collection.records] == [1, 1]
    assert sum(record.length for record in collection.records) == 6
    assert [provenance.record_prefix(record) for record in collection.records] == [
        ("A",),
        ("B",),
    ]


def test_record_selection_matches_across_artifacts() -> None:
    records, unmatched = selected_records(
        (sample("A"), sample("B")),
        "shared.1",
        component_id="bio.annotation_table",
    )
    assert len(records) == 2
    assert unmatched == ()


def test_missing_record_is_not_artifact_unavailability() -> None:
    records, unmatched = selected_records(
        (sample("A"), sample("B", record_id="other.1")),
        "shared.1",
        component_id="bio.annotation_table",
    )
    assert len(records) == 1
    assert unmatched == ("B",)


def test_no_matching_record_is_selection_error() -> None:
    with pytest.raises(ValueError, match="available record IDs"):
        selected_records(
            (sample("A"),),
            "missing.1",
            component_id="bio.annotation_table",
        )


def test_shape_validation_precedes_axis_resolution() -> None:
    store = Mock()
    context = cast(RenderContext, SimpleNamespace(store=store))

    with pytest.raises(ValueError):
        cohort.parse_cohort_parameters(
            context,
            "bio.annotation_table",
            {
                "artifact": "org.example.annotations.{sample}",
                "dimension": "sample",
                "round_digits": 2,
            },
            view="table",
        )
    store.require.assert_not_called()


def test_absent_catalog_is_unavailable() -> None:
    store = Mock()
    store.manifest = SimpleNamespace(dimensions={})
    context = cast(RenderContext, SimpleNamespace(store=store))

    with pytest.raises(ArtifactUnavailableError):
        cohort.parse_cohort_parameters(
            context,
            "bio.annotation_overview",
            {
                "artifact": "org.example.annotations.{sample}",
                "dimension": "sample",
            },
            view="overview",
        )
    store.require.assert_not_called()
