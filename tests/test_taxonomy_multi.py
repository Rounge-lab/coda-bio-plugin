"""Taxonomy comparison data, native figures, and real-store rendering."""

import json
from pathlib import Path
from typing import Any

import pytest
from workflow_coda.artifact_store import ArtifactStore
from workflow_coda.components import ComponentStatus, PlacementInfo
from workflow_coda.context import RenderContext
from workflow_coda.icons import IconLibrary, IconSource
from workflow_coda.manifest import MANIFEST_SCHEMA_VERSION
from workflow_coda.theme import DEFAULT_THEME_PAIR

from coda_bio_plugin.shared.multi_parameters import parse_multi_parameters
from coda_bio_plugin.taxonomy.comparison import (
    ComparisonCategory,
    RankComparison,
    TaxonomyComparison,
    build_comparison,
)
from coda_bio_plugin.taxonomy.components import TAXONOMY_COMPONENTS
from coda_bio_plugin.taxonomy.multi_figures import (
    _references,
    build_multi_abundance,
)
from coda_bio_plugin.taxonomy.multi_rendering import read_cohort

COMPONENT = "bio.taxonomy_multi_abundance"
AXIS = [
    {"value": "Profile A", "token": "a"},
    {"value": "Profile B", "token": "b"},
    {"value": "Profile C", "token": "c"},
]


def compact(body: str) -> str:
    return (
        "# schema_version=1.0\n"
        "# ranks=domain,genus\n"
        "# units=percent\n"
        "# denominator=supplied_features\n"
        "# completeness=complete\n"
        "feature_id\tdomain\tgenus\tabundance\n" + body
    )


def context(
    tmp_path: Path,
    reports: dict[str, str],
    *,
    fmt: str = "bio.taxonomy_abundance",
) -> RenderContext:
    artifacts = []
    for token, text in reports.items():
        filename = f"{token}.tsv"
        (tmp_path / filename).write_text(text, encoding="utf-8")
        artifacts.append(
            {
                "id": f"taxonomy-{token}",
                "type": f"org.example.taxonomy.{token}",
                "schema_version": "1.0",
                "path": filename,
                "format": fmt,
                "status": "complete",
            }
        )

    manifest = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "producer": {"name": "taxonomy-test", "version": "1"},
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
        "artifact": "org.example.taxonomy.{sample}",
        "dimension": "sample",
        **extra,
    }


def comparison(
    ctx: RenderContext,
    *,
    top_n: int = 10,
) -> TaxonomyComparison:
    spec = parse_multi_parameters(
        ctx,
        COMPONENT,
        parameters(),
        supports_table=False,
    )
    return build_comparison(
        read_cohort(ctx, COMPONENT, spec),
        top_n=top_n,
    )


def render(ctx: RenderContext, **extra: Any) -> Any:
    item = next(item for item in TAXONOMY_COMPONENTS if item.id == COMPONENT)
    return item.render(
        ctx,
        PlacementInfo(title="Ignored placement title"),
        parameters(**extra),
    )


def test_absent_and_missing_categories_are_not_zero(tmp_path: Path) -> None:
    ctx = context(
        tmp_path,
        {
            "a": compact("a1\tBacteria\tAlpha\t40\n"),
            "b": compact("b1\tBacteria\tAlpha\t\nb2\tBacteria\tBeta\t20\n"),
        },
    )
    data = comparison(ctx)
    genus = next(rank for rank in data.ranks if rank.rank == "genus")
    categories = {category.label: category for category in genus.categories}

    assert categories["Alpha"].values == (40.0, None)
    assert categories["Alpha"].known_values == (40.0, 0.0)
    assert categories["Beta"].values == (None, 20.0)
    assert len(data.samples) == 2
    assert data.identity_policy == "Exact full supplied lineage identity"


def test_partial_stacks_keep_established_values(tmp_path: Path) -> None:
    ctx = context(
        tmp_path,
        {
            "a": compact("a1\tBacteria\tAlpha\t40\n"),
            "b": compact("b1\tBacteria\tBeta\t20\n"),
        },
    )
    data = comparison(ctx)
    figure, description, _binding = build_multi_abundance(
        DEFAULT_THEME_PAIR,
        data,
        initial_rank="genus",
    )
    payload = figure.to_plotly_json()
    visible = [trace for trace in payload["data"] if trace["visible"]]
    bars = {trace["name"]: trace for trace in visible if trace["type"] == "bar"}

    assert list(bars["Alpha"]["x"]) == [40.0, None]
    assert list(bars["Beta"]["x"]) == [None, 20.0]
    assert all(trace["orientation"] == "h" for trace in bars.values())

    indicator = next(trace for trace in visible if trace["type"] == "scatter")
    assert list(indicator["x"]) == [0, 0]
    assert indicator["marker"]["symbol"] == "x"
    assert indicator["name"] == "Incomplete composition"
    assert "not a complete profile total" in indicator["hovertemplate"]
    assert "without normalization" in description
    assert payload["layout"]["barmode"] == "stack"


def test_other_does_not_replace_missing_values_with_lower_bounds(
    tmp_path: Path,
) -> None:
    ctx = context(
        tmp_path,
        {
            "a": compact(
                "a1\tBacteria\tAlpha\t60\n"
                "a2\tBacteria\tBeta\t20\n"
                "a3\tBacteria\tGamma\t10\n"
            ),
            "b": compact(
                "b1\tBacteria\tAlpha\t50\n"
                "b2\tBacteria\tBeta\t\n"
                "b3\tBacteria\tGamma\t5\n"
            ),
        },
    )
    data = comparison(ctx, top_n=1)
    genus = next(rank for rank in data.ranks if rank.rank == "genus")

    assert genus.categories[0].label == "Alpha"
    other = next(category for category in genus.categories if category.kind == "other")
    assert other.values == (30.0, None)
    assert other.known_values == (30.0, 5.0)


def category(key: str, kind: str = "assigned") -> ComparisonCategory:
    return ComparisonCategory(
        key=(key,),
        kind=kind,
        label=key,
        values=(),
        known_values=(),
    )


def test_colors_restart_per_rank_and_muted_categories_do_not_consume_slots() -> None:
    data = TaxonomyComparison(
        samples=(),
        units="percent",
        denominator="supplied_features",
        identity_policy="fixture",
        ranks=(
            RankComparison(
                rank="domain",
                label="Domain",
                categories=(
                    category("unknown", "unknown"),
                    category("domain-a"),
                    category("domain-b"),
                ),
            ),
            RankComparison(
                rank="genus",
                label="Genus",
                categories=(
                    category("genus-a"),
                    category("unresolved", "unresolved"),
                    category("genus-b"),
                    category("other", "other"),
                    category("genus-c"),
                ),
            ),
        ),
    )

    assert _references(data, 2) == (
        ("muted", "series-1", "series-2", "muted"),
        (
            "series-1",
            "muted",
            "series-2",
            "muted",
            "series-1",
            "muted",
        ),
    )


def test_native_rank_buttons_select_exact_trace_groups(tmp_path: Path) -> None:
    ctx = context(
        tmp_path,
        {
            "a": compact("a1\tBacteria\tAlpha\t40\n"),
            "b": compact("b1\tBacteria\tBeta\t20\n"),
        },
    )
    data = comparison(ctx)
    figure, _description, _binding = build_multi_abundance(
        DEFAULT_THEME_PAIR,
        data,
        initial_rank="genus",
    )
    payload = figure.to_plotly_json()
    menu = payload["layout"]["updatemenus"][0]
    trace_ranks = [
        rank.rank for rank in data.ranks for _ in range(len(rank.categories) + 1)
    ]

    assert menu["type"] == "dropdown"
    assert menu["active"] == 1
    assert [trace["visible"] for trace in payload["data"]] == [
        rank == "genus" for rank in trace_ranks
    ]

    for rank, button in zip(data.ranks, menu["buttons"], strict=True):
        assert button["method"] == "update"
        assert button["label"] == rank.label
        assert button["args"][0] == {
            "visible": [key == rank.rank for key in trace_ranks]
        }


def test_theme_bindings_change_presentation_not_reader_state(tmp_path: Path) -> None:
    ctx = context(
        tmp_path,
        {
            "a": compact("a1\tBacteria\tAlpha\t40\n"),
            "b": compact("b1\tBacteria\tBeta\t20\n"),
        },
    )
    data = comparison(ctx)
    figure, _description, binding = build_multi_abundance(
        DEFAULT_THEME_PAIR,
        data,
        initial_rank="genus",
    )
    payload = figure.to_plotly_json()
    refs = [
        reference
        for rank_refs in _references(data, len(DEFAULT_THEME_PAIR.light.series))
        for reference in rank_refs
    ]

    assert set(binding.light.layout) == set(binding.dark.layout)

    for theme, style in (
        (DEFAULT_THEME_PAIR.light, binding.light),
        (DEFAULT_THEME_PAIR.dark, binding.dark),
    ):
        assert len(style.traces) == len(payload["data"])
        assert style.layout["updatemenus[0].bgcolor"] == theme.colors["surface"]
        assert style.layout["updatemenus[0].font.family"] == theme.font_body
        assert "updatemenus[0].active" not in style.layout
        assert "updatemenus[0].buttons" not in style.layout
        assert not any(
            key.endswith((".range", ".autorange", ".categoryarray"))
            for key in style.layout
        )

        for reference, updates in zip(refs, style.traces, strict=True):
            assert updates == {
                "marker.color": theme.resolve_color(COMPONENT, reference)
            }


def test_component_keeps_missing_profile_visible(tmp_path: Path) -> None:
    ctx = context(
        tmp_path,
        {
            "a": compact("a1\tBacteria\tAlpha\t40\n"),
            "b": compact("b1\tBacteria\tBeta\t20\n"),
        },
    )
    result = render(ctx, rank="genus", caption="<caption>&")

    assert result.status is ComponentStatus.OK
    assert result.html is not None
    assert "Included 2 of 3 selected profiles." in result.html
    assert "Profile C" in result.html
    assert "Ignored placement title" not in result.html
    assert "&lt;caption&gt;&amp;" in result.html
    assert result.html.count('data-coda-figure-theme="') == 1
    assert "a partial stack is not a complete profile total" in result.html
    assert "<table" not in result.html


@pytest.mark.parametrize("reports", [{}, {"a": compact("a1\tBacteria\tAlpha\t40\n")}])
def test_comparison_requires_two_available_profiles(
    tmp_path: Path,
    reports: dict[str, str],
) -> None:
    result = render(context(tmp_path, reports))
    assert result.status is ComponentStatus.UNAVAILABLE


@pytest.mark.parametrize(
    "extra",
    [
        {"top_n": True},
        {"top_n": 0},
        {"top_n": -1},
        {"top_n": 1.5},
        {"rank": None},
        {"rank": ""},
        {"rank": "  "},
        {"include_table": True},
        {"unexpected": True},
    ],
)
def test_parameter_errors_precede_malformed_reads(
    tmp_path: Path,
    extra: dict[str, Any],
) -> None:
    ctx = context(tmp_path, {"a": "not taxonomy"})
    with pytest.raises(ValueError, match=COMPONENT):
        render(ctx, **extra)


def test_undeclared_initial_rank_is_rejected(tmp_path: Path) -> None:
    ctx = context(
        tmp_path,
        {
            "a": compact("a1\tBacteria\tAlpha\t40\n"),
            "b": compact("b1\tBacteria\tBeta\t20\n"),
        },
    )
    with pytest.raises(ValueError, match="not declared"):
        render(ctx, rank="species")
