"""Multi-fastp figure data, gaps, panel policies, and theme bindings."""

from types import SimpleNamespace
from typing import cast

import pytest
from workflow_coda.theme import ThemePair

from coda_bio_plugin.fastp import multi_figures as figures
from coda_bio_plugin.fastp.multi_rendering import SampleSection
from coda_bio_plugin.fastp.parser import (
    FastpFilteringResult,
    FastpInsertSize,
    FastpRead,
)

pytest.importorskip("plotly")


@pytest.fixture
def pair() -> ThemePair:
    def theme(
        series: tuple[str, ...],
        bands: tuple[str, str, str],
    ) -> SimpleNamespace:
        return SimpleNamespace(
            series=series,
            colors={
                "surface": "#ffffff",
                "border": "#888888",
                "danger": bands[0],
                "warning": bands[1],
                "success": bands[2],
            },
            font_body="sans-serif",
            text_on=lambda background: "#111111",
        )

    return cast(
        ThemePair,
        SimpleNamespace(
            light=theme(
                ("#112233", "#445566", "#778899"),
                ("#cc1122", "#ddaa22", "#22aa44"),
            ),
            dark=theme(
                ("#aabbcc", "#ddeeff", "#8899aa"),
                ("#ff6677", "#ffdd66", "#66dd88"),
            ),
        ),
    )


def sample[T](label: str, section: T | None) -> SampleSection[T]:
    return cast(
        SampleSection[T],
        SimpleNamespace(
            sample=SimpleNamespace(
                address=SimpleNamespace(
                    binding=SimpleNamespace(value=label),
                )
            ),
            section=section,
            unavailable=None if section is not None else "Unavailable",
        ),
    )


def read(cycles: int) -> FastpRead:
    return FastpRead(
        total_reads=10,
        total_bases=100,
        q20_bases=90,
        q30_bases=80,
        q40_bases=None,
        total_cycles=cycles,
        quality_curves={
            name: tuple(30.0 + index for index in range(cycles))
            for name in ("A", "T", "C", "G", "mean")
        },
        content_curves={
            name: tuple(0.25 for _ in range(cycles))
            for name in ("A", "T", "C", "G", "N", "GC")
        },
        kmer_count=None,
    )


def test_filtering_preserves_absent_optional_outcome(pair: ThemePair) -> None:
    samples = (
        sample("A", FastpFilteringResult(10, 2, 1, 0)),
        sample("B", FastpFilteringResult(20, 3, 0, 1, 0)),
    )
    figure, _description, binding = figures.build_filtering_result(pair, samples)
    data = figure.to_plotly_json()

    assert data["layout"]["barmode"] == "stack"
    assert len(data["data"]) == 5
    assert list(data["data"][-1]["x"]) == [None, 0]
    assert data["data"][0]["orientation"] == "h"
    assert len(binding.light.traces) == 5
    assert len(binding.dark.traces) == 5


def test_all_zero_filtering_is_valid(pair: ThemePair) -> None:
    figure, _description, _binding = figures.build_filtering_result(
        pair,
        (sample("A", FastpFilteringResult(0, 0, 0, 0)),),
    )
    assert all(list(trace["x"]) == [0] for trace in figure.to_plotly_json()["data"])


def test_insert_size_preserves_zeros_and_missing_tails(pair: ThemePair) -> None:
    samples: tuple[SampleSection[FastpInsertSize], ...] = (
        sample("Missing", None),
        sample("A", FastpInsertSize(1, 99, (0, 3))),
        sample("B", FastpInsertSize(2, 7, (1, 2, 4))),
    )
    figure, description, binding = figures.build_insert_size(pair, samples)
    data = figure.to_plotly_json()["data"]

    assert list(data[0]["x"]) == [0, 1, 2]
    assert list(data[0]["y"]) == [0, 3, None]
    assert list(data[1]["y"]) == [1, 2, 4]
    assert data[0]["connectgaps"] is False
    assert data[0]["line"]["color"] == "#445566"
    assert binding.dark.traces[0]["line.color"] == "#ddeeff"
    assert "Unknown counts are not plotted" in description


def test_quality_has_five_panels_and_shared_range(pair: ThemePair) -> None:
    figure, _description, binding = figures.build_quality_curves(
        pair,
        (
            (
                "read1_before_filtering",
                (sample("A", read(2)), sample("B", read(3))),
            ),
        ),
        include_per_base=True,
    )
    data = figure.to_plotly_json()

    assert len(data["data"]) == 10
    assert (
        data["layout"]["annotations"][0]["text"]
        == "Read1 before filtering — Mean quality"
    )
    assert list(data["data"][0]["y"]) == [30.0, 31.0, None]
    assert sum(trace["showlegend"] for trace in data["data"]) == 2
    assert len(binding.dark.traces) == 10

    first_range = data["layout"]["yaxis"]["range"]
    for index in range(2, 6):
        assert data["layout"][f"yaxis{index}"]["range"] == first_range
        assert f"yaxis{index}.linecolor" in binding.dark.layout


def test_content_has_six_fixed_percentage_panels(pair: ThemePair) -> None:
    samples: tuple[SampleSection[FastpRead], ...] = (
        sample("A", read(2)),
        sample("Missing", None),
        sample("B", read(3)),
    )
    figure, _description, binding = figures.build_content_curves(
        pair,
        (("read1_before_filtering", samples),),
    )
    data = figure.to_plotly_json()

    assert len(data["data"]) == 6
    for trace in data["data"]:
        assert trace["zmin"] == 0
        assert trace["zmax"] == 100
        assert list(trace["y"]) == [
            "A — R1",
            "Missing — R1",
            "B — R1",
        ]
        assert list(trace["z"][0]) == [25.0, 25.0, None]
        assert list(trace["z"][1]) == [None, None, None]
        assert list(trace["z"][2]) == [25.0, 25.0, 25.0]
        assert trace["hoverongaps"] is False

    assert len(binding.dark.traces) == 6
    assert "yaxis6.linecolor" in binding.dark.layout


def test_empty_sections_do_not_create_quality_traces(pair: ThemePair) -> None:
    figure, _description, binding = figures.build_quality_curves(
        pair,
        (
            (
                "read1_before_filtering",
                (sample("Empty", read(0)), sample("A", read(2))),
            ),
        ),
        include_per_base=True,
    )
    data = figure.to_plotly_json()["data"]

    assert len(data) == 5
    assert data[0]["line"]["color"] == "#445566"
    assert len(binding.light.traces) == 5


def test_empty_content_sections_remain_blank_rows(pair: ThemePair) -> None:
    figure, _description, _binding = figures.build_content_curves(
        pair,
        (
            (
                "read1_before_filtering",
                (sample("Empty", read(0)), sample("A", read(2))),
            ),
        ),
    )
    first = figure.to_plotly_json()["data"][0]

    assert list(first["y"]) == ["Empty — R1", "A — R1"]
    assert list(first["z"][0]) == [None, None]


def test_builders_reject_inputs_without_plot_data(pair: ThemePair) -> None:
    with pytest.raises(ValueError, match="present sections"):
        figures.build_filtering_result(pair, ())

    with pytest.raises(ValueError, match="histogram bins"):
        figures.build_insert_size(
            pair,
            (sample("Empty", FastpInsertSize(0, 0, ())),),
        )

    with pytest.raises(ValueError, match="supplied cycles"):
        figures.build_quality_curves(
            pair,
            (("read1_before_filtering", (sample("Empty", read(0)),)),),
        )

    with pytest.raises(ValueError, match="supplied cycles"):
        figures.build_content_curves(
            pair,
            (("read1_before_filtering", (sample("Empty", read(0)),)),),
        )


def test_quality_defaults_to_mean_only(pair: ThemePair) -> None:
    figure, description, binding = figures.build_quality_curves(
        pair,
        (
            (
                "read1_before_filtering",
                (sample("A", read(2)), sample("B", read(3))),
            ),
        ),
    )
    data = figure.to_plotly_json()

    assert len(data["data"]) == 2
    assert len(data["layout"]["annotations"]) == 1
    assert (
        data["layout"]["annotations"][0]["text"]
        == "Read1 before filtering — Mean quality"
    )
    assert list(data["data"][0]["y"]) == [30.0, 31.0, None]
    assert len(binding.dark.traces) == 2
    assert "Only mean quality is displayed" in description


@pytest.mark.parametrize(
    ("include_per_base", "panel_count"),
    ((False, 2), (True, 10)),
)
def test_quality_includes_both_reads_with_consistent_sample_colors(
    pair: ThemePair,
    include_per_base: bool,
    panel_count: int,
) -> None:
    groups: tuple[figures.ReadGroup, ...] = (
        (
            "read1_after_filtering",
            (sample("A", read(3)), sample("B", read(2))),
        ),
        (
            "read2_after_filtering",
            (sample("A", None), sample("B", read(2))),
        ),
    )
    figure, _description, binding = figures.build_quality_curves(
        pair,
        groups,
        include_per_base=include_per_base,
    )
    data = figure.to_plotly_json()

    panels_per_read = 5 if include_per_base else 1
    read2_trace_index = panels_per_read * 2

    assert len(data["layout"]["annotations"]) == panel_count
    assert len(data["data"]) == panels_per_read * 3
    assert sum(trace["showlegend"] for trace in data["data"]) == 2

    read2_trace = data["data"][read2_trace_index]
    assert read2_trace["name"] == "B"
    assert read2_trace["line"]["color"] == "#445566"
    assert read2_trace["legendgroup"] == "sample-1"
    assert read2_trace["showlegend"] is False
    assert list(read2_trace["y"]) == [30.0, 31.0, None]
    assert read2_trace["connectgaps"] is False
    assert binding.dark.traces[read2_trace_index]["line.color"] == "#ddeeff"

    first_range = data["layout"]["yaxis"]["range"]
    for index in range(2, panel_count + 1):
        assert data["layout"][f"yaxis{index}"]["range"] == first_range


def test_content_combines_reads_and_retains_missing_read_rows(
    pair: ThemePair,
) -> None:
    groups: tuple[figures.ReadGroup, ...] = (
        (
            "read1_before_filtering",
            (sample("A", read(3)), sample("B", read(2))),
        ),
        (
            "read2_before_filtering",
            (sample("A", None), sample("B", read(2))),
        ),
    )
    figure, _description, binding = figures.build_content_curves(pair, groups)
    data = figure.to_plotly_json()

    assert len(data["data"]) == 6
    assert len(data["layout"]["annotations"]) == 6

    for trace in data["data"]:
        assert list(trace["y"]) == [
            "A — R1",
            "A — R2",
            "B — R1",
            "B — R2",
        ]
        assert list(trace["z"][0]) == [25.0, 25.0, 25.0]
        assert list(trace["z"][1]) == [None, None, None]
        assert list(trace["z"][2]) == [25.0, 25.0, None]
        assert list(trace["z"][3]) == [25.0, 25.0, None]
        assert trace["zmin"] == 0
        assert trace["zmax"] == 100
        assert trace["hoverongaps"] is False

    assert len(binding.dark.traces) == 6
    assert "yaxis6.linecolor" in binding.dark.layout


@pytest.mark.parametrize("include_per_base", (False, True))
def test_quality_background_bands_match_fastqc(
    pair: ThemePair,
    include_per_base: bool,
) -> None:
    figure, description, binding = figures.build_quality_curves(
        pair,
        (
            ("read1_before_filtering", (sample("A", read(3)),)),
            ("read2_before_filtering", (sample("A", read(2)),)),
        ),
        include_per_base=include_per_base,
    )
    layout = figure.to_plotly_json()["layout"]
    panel_count = 10 if include_per_base else 2

    assert len(layout["shapes"]) == panel_count * 3
    assert layout["yaxis"]["range"] == [0, 40]
    assert "Background bands match FastQC" in description

    for panel in range(panel_count):
        suffix = "" if panel == 0 else str(panel + 1)
        assert layout[f"yaxis{suffix}"]["range"] == [0, 40]

        for band, (bottom, top, token) in enumerate(
            (
                (0, 20, "danger"),
                (20, 28, "warning"),
                (28, 40, "success"),
            )
        ):
            index = panel * 3 + band
            shape = layout["shapes"][index]

            assert shape["y0"] == bottom
            assert shape["y1"] == top
            assert shape["yref"] == f"y{suffix}"
            assert shape["xref"] == f"x{suffix} domain"
            assert shape["fillcolor"] == pair.light.colors[token]
            assert shape["opacity"] == 0.15
            assert shape["line"]["width"] == 0
            assert shape["layer"] == "below"

            key = f"shapes[{index}].fillcolor"
            assert binding.light.layout[key] == pair.light.colors[token]
            assert binding.dark.layout[key] == pair.dark.colors[token]


def test_quality_range_preserves_values_outside_standard_bands(
    pair: ThemePair,
) -> None:
    from dataclasses import replace

    section = replace(
        read(2),
        quality_curves={name: (-5.0, 50.0) for name in ("A", "T", "C", "G", "mean")},
    )
    figure, _description, _binding = figures.build_quality_curves(
        pair,
        (("read1_before_filtering", (sample("A", section),)),),
    )
    layout = figure.to_plotly_json()["layout"]
    low, high = layout["yaxis"]["range"]

    assert low < -5
    assert high > 50
    assert layout["shapes"][0]["y0"] == low
    assert layout["shapes"][2]["y1"] == high
