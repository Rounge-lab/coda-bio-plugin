"""Multi-fastp component orchestration and unavailable/empty outcomes."""

from types import SimpleNamespace
from typing import cast
from unittest.mock import Mock

import pytest
from workflow_coda.artifact_store import JsonValue
from workflow_coda.components import (
    ComponentParameters,
    PlacementInfo,
    RenderedComponent,
    ReportComponent,
)
from workflow_coda.context import RenderContext
from workflow_coda.errors import ArtifactReadError

from coda_bio_plugin.fastp import multi_components as components
from coda_bio_plugin.fastp.multi_parameters import FastpMultiRenderSpec
from coda_bio_plugin.fastp.multi_rendering import SampleReport
from coda_bio_plugin.fastp.parser import parse_fastp
from coda_bio_plugin.plugin import get_plugin
from coda_bio_plugin.shared.multi_parameters import MultiRenderSpec


def component(component_id: str) -> ReportComponent:
    return next(
        item for item in components.FASTP_MULTI_COMPONENTS if item.id == component_id
    )


def sample(
    payload: dict[str, JsonValue] | None,
    label: str = "A",
) -> SampleReport:
    return cast(
        SampleReport,
        SimpleNamespace(
            address=SimpleNamespace(
                binding=SimpleNamespace(value=label),
                artifact_type=f"org.example.fastp.{label.lower()}",
            ),
            report=parse_fastp(payload) if payload is not None else None,
            unavailable="Artifact unavailable" if payload is None else None,
        ),
    )


def empty_read_payload() -> dict[str, JsonValue]:
    """A reported read section with valid metadata but no supplied cycles."""
    return {
        "total_reads": 0,
        "total_bases": 0,
        "q20_bases": 0,
        "q30_bases": 0,
        "total_cycles": 0,
        "quality_curves": {
            "mean": [],
            "A": [],
            "T": [],
            "C": [],
            "G": [],
        },
        "content_curves": {
            "A": [],
            "T": [],
            "C": [],
            "G": [],
            "N": [],
            "GC": [],
        },
    }


@pytest.fixture
def setup(monkeypatch: pytest.MonkeyPatch) -> Mock:
    selection = MultiRenderSpec(
        dimension="sample",
        samples=(),
        caption="<caption>",
        include_table=True,
        max_visible_rows=2,
        copy_rows="visible",
    )
    spec = FastpMultiRenderSpec(selection=selection, section=None)
    load = Mock(return_value=(spec, (sample({}),)))
    monkeypatch.setattr(components, "_load", load)
    monkeypatch.setattr(
        components.multi_tables,
        "plain_table_html",
        lambda context, headers, rows, spec: f"<table>{headers!r}{rows!r}</table>",
    )
    monkeypatch.setattr(
        components,
        "disclosure_html",
        lambda context, title, body, **kwargs: f"<details>{body}</details>",
    )
    return load


def render(component_id: str) -> RenderedComponent:
    return component(component_id).render(
        cast(RenderContext, SimpleNamespace(theme=None)),
        cast(PlacementInfo, None),
        cast(ComponentParameters, {}),
    )


def test_multi_registration() -> None:
    registered = tuple(
        item
        for item in get_plugin().components
        if item.id.startswith("bio.fastp_multi_")
    )
    assert registered == components.FASTP_MULTI_COMPONENTS


@pytest.mark.parametrize(
    "item",
    components.FASTP_MULTI_COMPONENTS,
    ids=lambda item: item.id,
)
def test_missing_sections_do_not_render_figures(
    setup: Mock,
    item: ReportComponent,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec, cohort = setup.return_value
    setup.return_value = (
        FastpMultiRenderSpec(
            selection=spec.selection,
            section="read1_after_filtering",
        ),
        cohort,
    )
    builder = Mock(side_effect=AssertionError("Unexpected figure"))
    for name in (
        "build_filtering_result",
        "build_insert_size",
        "build_quality_curves",
        "build_content_curves",
    ):
        monkeypatch.setattr(components.multi_figures, name, builder)

    result = render(item.id)
    assert result.html is None
    builder.assert_not_called()


def test_empty_insert_size_renders_metadata_and_complete_table(
    setup: Mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec, _cohort = setup.return_value
    setup.return_value = (
        spec,
        (
            sample({"insert_size": {"peak": 0, "unknown": 12, "histogram": []}}),
            sample(None, "B"),
        ),
    )
    metadata = Mock(return_value="<p>Insert metadata</p>")
    monkeypatch.setattr(components.multi_tables, "insert_metadata_html", metadata)
    builder = Mock()
    monkeypatch.setattr(components.multi_figures, "build_insert_size", builder)

    result = render("bio.fastp_multi_insert_size")

    assert result.html is not None
    assert "Insert metadata" in result.html
    assert "no histogram bins" in result.html
    assert "<details>" in result.html
    assert "&lt;caption&gt;" in result.html
    assert len(metadata.call_args.args[1]) == 2
    builder.assert_not_called()


def test_partial_duplication_retains_unavailable_sample(
    setup: Mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec, _cohort = setup.return_value
    setup.return_value = (
        spec,
        (sample({"duplication": {"rate": 0.2}}), sample(None, "B")),
    )
    builder = Mock(return_value="<table>Duplication</table>")
    monkeypatch.setattr(
        components.multi_tables,
        "decorated_table_html",
        builder,
    )

    result = render("bio.fastp_multi_duplication")

    assert result.html is not None
    assert "Duplication" in result.html
    builder.assert_called_once()

    rows = builder.call_args.args[2]
    assert len(rows) == 2
    assert rows[0][0].text == "A"
    assert rows[0][1].number == 20.0
    assert rows[1][0].text == "B"
    assert rows[1][1].number is None
    assert rows[1][2].text == "Artifact unavailable"
    assert builder.call_args.args[3] is spec


def test_read_errors_are_not_unavailable_outcomes(setup: Mock) -> None:
    setup.side_effect = ArtifactReadError("Malformed report")
    with pytest.raises(ArtifactReadError, match="Malformed"):
        render("bio.fastp_multi_overview")


def test_component_roster() -> None:
    assert {item.id for item in components.FASTP_MULTI_COMPONENTS} == {
        "bio.fastp_multi_overview",
        "bio.fastp_multi_duplication",
        "bio.fastp_multi_adapter_cutting",
        "bio.fastp_multi_filtering_result",
        "bio.fastp_multi_insert_size",
        "bio.fastp_multi_quality_curves",
        "bio.fastp_multi_content_curves",
        "bio.fastp_multi_read_statistics",
    }


@pytest.mark.parametrize(
    "component_id",
    (
        "bio.fastp_multi_quality_curves",
        "bio.fastp_multi_content_curves",
    ),
)
@pytest.mark.parametrize("include_read2", (False, True))
def test_stage_selects_available_reads(
    setup: Mock,
    monkeypatch: pytest.MonkeyPatch,
    component_id: str,
    include_read2: bool,
) -> None:
    spec, _cohort = setup.return_value
    payload: dict[str, JsonValue] = {
        "read1_before_filtering": empty_read_payload(),
    }
    if include_read2:
        payload["read2_before_filtering"] = empty_read_payload()

    setup.return_value = (
        FastpMultiRenderSpec(
            selection=spec.selection,
            section=None,
            stage="before_filtering",
        ),
        (sample(payload),),
    )

    selected_groups: list[tuple[components.multi_figures.ReadGroup, ...]] = []
    original = components._read_groups

    def capture_groups(
        component_id: str,
        cohort: tuple[SampleReport, ...],
        spec: FastpMultiRenderSpec,
    ) -> tuple[components.multi_figures.ReadGroup, ...]:
        groups = original(component_id, cohort, spec)
        selected_groups.append(groups)
        return groups

    monkeypatch.setattr(components, "_read_groups", capture_groups)

    metadata = Mock(side_effect=AssertionError("Metadata belongs to its own component"))
    monkeypatch.setattr(
        components.multi_tables,
        "read_metadata_html",
        metadata,
    )

    result = render(component_id)

    assert result.html is not None
    assert "The selected read sections contain no cycles." in result.html
    assert "<details>" in result.html  # Optional complete curve data remains.
    assert "Read section:" not in result.html
    metadata.assert_not_called()

    assert len(selected_groups) == 1
    groups = selected_groups[0]
    assert [name for name, _samples in groups] == [
        "read1_before_filtering",
        "read2_before_filtering",
    ]
    assert groups[0][1][0].section is not None
    assert (groups[1][1][0].section is not None) is include_read2


def test_stage_retains_sample_missing_read2(
    setup: Mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec, _cohort = setup.return_value
    setup.return_value = (
        FastpMultiRenderSpec(
            selection=spec.selection,
            section=None,
            stage="after_filtering",
        ),
        (
            sample(
                {
                    "read1_after_filtering": empty_read_payload(),
                    "read2_after_filtering": empty_read_payload(),
                },
            ),
            sample(
                {"read1_after_filtering": empty_read_payload()},
                "B",
            ),
        ),
    )
    metadata = Mock(return_value="<p>Read metadata</p>")
    monkeypatch.setattr(
        components.multi_tables,
        "read_metadata_html",
        metadata,
    )

    result = render("bio.fastp_multi_read_statistics")

    assert result.html is not None
    assert metadata.call_count == 2
    read2_samples = metadata.call_args_list[1].args[1]
    assert len(read2_samples) == 2
    assert read2_samples[0].section is not None
    assert read2_samples[1].section is None
    assert read2_samples[1].unavailable is not None
    assert "read1 after filtering" in result.html
    assert "read2 after filtering" in result.html
    assert "Read metadata" in result.html


@pytest.mark.parametrize("include_read2", (False, True))
def test_read_statistics_stage_preserves_both_selected_sections(
    setup: Mock,
    monkeypatch: pytest.MonkeyPatch,
    include_read2: bool,
) -> None:
    spec, _cohort = setup.return_value
    payload: dict[str, JsonValue] = {
        "read1_before_filtering": empty_read_payload(),
    }
    if include_read2:
        payload["read2_before_filtering"] = empty_read_payload()

    setup.return_value = (
        FastpMultiRenderSpec(
            selection=spec.selection,
            section=None,
            stage="before_filtering",
        ),
        (sample(payload),),
    )
    metadata = Mock(return_value="<table>Read metadata</table>")
    monkeypatch.setattr(
        components.multi_tables,
        "read_metadata_html",
        metadata,
    )

    result = render("bio.fastp_multi_read_statistics")

    assert result.html is not None
    assert "read1 before filtering" in result.html
    assert "read2 before filtering" in result.html
    assert "&lt;caption&gt;" in result.html
    assert metadata.call_count == 2

    read1_samples = metadata.call_args_list[0].args[1]
    read2_samples = metadata.call_args_list[1].args[1]
    assert read1_samples[0].section is not None
    assert (read2_samples[0].section is not None) is include_read2
    if not include_read2:
        assert read2_samples[0].unavailable is not None


def test_read_statistics_explicit_section(
    setup: Mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec, _cohort = setup.return_value
    setup.return_value = (
        FastpMultiRenderSpec(
            selection=spec.selection,
            section="read1_after_filtering",
        ),
        (
            sample({"read1_after_filtering": empty_read_payload()}),
            sample(None, "B"),
        ),
    )
    metadata = Mock(return_value="<table>Read metadata</table>")
    monkeypatch.setattr(
        components.multi_tables,
        "read_metadata_html",
        metadata,
    )

    result = render("bio.fastp_multi_read_statistics")

    assert result.html is not None
    assert "read1 after filtering" in result.html
    assert "read2 after filtering" not in result.html
    metadata.assert_called_once()
    selected = metadata.call_args.args[1]
    assert len(selected) == 2
    assert selected[0].section is not None
    assert selected[1].section is None
    assert selected[1].unavailable == "Artifact unavailable"


def test_overview_repeats_identity_and_availability_in_complete_rows(
    setup: Mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from dataclasses import replace

    from coda_bio_plugin.fastp.parser import FastpSummary, FastpSummaryMetrics

    metrics = FastpSummaryMetrics(
        total_reads=10,
        total_bases=100,
        q20_bases=90,
        q30_bases=80,
        q20_rate=0.9,
        q30_rate=0.8,
        read1_mean_length=10,
        gc_content=0.5,
    )

    original = sample({})
    assert original.report is not None
    selected = cast(
        SampleReport,
        SimpleNamespace(
            address=original.address,
            report=replace(
                original.report,
                summary=FastpSummary(metrics, metrics),
            ),
            unavailable=None,
        ),
    )

    spec, _ = setup.return_value
    setup.return_value = (spec, (selected, sample(None, "B")))

    builder = Mock(return_value="<table>Overview</table>")
    monkeypatch.setattr(
        components.multi_tables,
        "decorated_table_html",
        builder,
    )
    monkeypatch.setattr(
        components.multi_tables,
        "disclosure_html",
        lambda context, title, body, **kwargs: f"<details>{body}</details>",
    )

    result = render("bio.fastp_multi_overview")
    assert result.html is not None
    builder.assert_called_once()

    columns, rows = builder.call_args.args[1:3]
    assert len(rows) == 4
    assert all(len(row) == len(columns) for row in rows)
    assert [row[0].text for row in rows] == ["A", "A", "B", "B"]
    assert [row[1].text for row in rows] == [
        "Before",
        "After",
        "Before",
        "After",
    ]
    assert rows[0][-1].text == rows[1][-1].text == "Available"
    assert rows[2][-1].text == rows[3][-1].text == "Artifact unavailable"

    assert columns[0].force_text
    assert columns[1].force_text
    assert columns[-1].force_text
