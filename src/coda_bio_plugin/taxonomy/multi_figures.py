"""Native rank-switching taxonomy comparison figures.

Rank views are embedded once. Dropdowns change trace visibility;
theme bindings change presentation without resetting reader state.
"""

import html

from workflow_coda.artifact_store import JsonValue
from workflow_coda.theme import Theme, ThemePair

from ..shared.figures import (
    FigureResult,
    TraceUpdates,
    bind_theme,
    plotly,
    style_figure,
)
from .comparison import TaxonomyComparison


def _selector_layout(theme: Theme) -> dict[str, JsonValue]:
    """Theme supported native control properties without resetting state."""
    return {
        "updatemenus[0].bgcolor": theme.colors["surface"],
        "updatemenus[0].bordercolor": theme.colors["border"],
        "updatemenus[0].font.color": theme.text_on(theme.colors["surface"]),
        "updatemenus[0].font.family": theme.font_body,
    }


def _references(
    comparison: TaxonomyComparison,
    palette_length: int,
) -> tuple[tuple[str, ...], ...]:
    """Assign an independent categorical palette to each rank."""
    references: list[tuple[str, ...]] = []

    for rank in comparison.ranks:
        assigned: dict[tuple[str, ...], str] = {}
        current: list[str] = []

        for category in rank.categories:
            if category.kind in ("unknown", "unresolved", "other"):
                reference = "muted"
            else:
                existing = assigned.get(category.key)
                if existing is None:
                    reference = f"series-{len(assigned) % palette_length + 1}"
                    assigned[category.key] = reference
                else:
                    reference = existing
            current.append(reference)

        # Each rank also has one availability-indicator trace.
        current.append("muted")
        references.append(tuple(current))

    return tuple(references)


def _trace_updates(
    theme: Theme,
    references: tuple[tuple[str, ...], ...],
) -> TraceUpdates:
    return tuple(
        {
            "marker.color": theme.resolve_color(
                "bio.taxonomy_multi_abundance", reference
            ),
        }
        for rank_references in references
        for reference in rank_references
    )


def build_multi_abundance(
    pair: ThemePair,
    comparison: TaxonomyComparison,
    *,
    initial_rank: str,
) -> FigureResult:
    """Build stacked compositions with native per-rank visibility."""
    ranks = comparison.ranks
    rank_keys = tuple(rank.rank for rank in ranks)
    if initial_rank not in rank_keys:
        raise ValueError(
            f"Taxonomy comparison: rank {initial_rank!r} is not "
            f"declared; available ranks are {rank_keys!r}"
        )

    go = plotly(subject="Taxonomy comparison")
    figure = go.Figure()
    labels = [
        html.escape(sample.address.binding.value) for sample in comparison.samples
    ]
    references = _references(comparison, len(pair.light.series))
    trace_ranks: list[str] = []
    incomplete_count = 0

    for rank_index, rank in enumerate(ranks):
        complete = [
            all(category.values[index] is not None for category in rank.categories)
            for index in range(len(comparison.samples))
        ]
        # A rank with no established categories has no composition to draw.
        if not rank.categories:
            complete = [False] * len(comparison.samples)

        incomplete_count += sum(not value for value in complete)

        for category_index, category in enumerate(rank.categories):
            figure.add_trace(
                go.Bar(
                    x=list(category.values),
                    y=labels,
                    orientation="h",
                    name=html.escape(category.label),
                    visible=rank.rank == initial_rank,
                    marker={
                        "color": pair.light.resolve_color(
                            "bio.taxonomy_multi_abundance",
                            references[rank_index][category_index],
                        ),
                        "line": {"width": 0},
                    },
                    customdata=[
                        [
                            html.escape(rank.label),
                            html.escape(category.kind),
                        ]
                        for _label in labels
                    ],
                    hovertemplate=(
                        "Profile: %{y}<br>"
                        "Rank: %{customdata[0]}<br>"
                        f"Category: {html.escape(category.label)}<br>"
                        "Category kind: %{customdata[1]}<br>"
                        f"Abundance ({html.escape(comparison.units)}): "
                        "%{x}<extra></extra>"
                    ),
                )
            )
            trace_ranks.append(rank.rank)

        figure.add_trace(
            go.Scatter(
                x=[None if established else 0 for established in complete],
                y=labels,
                mode="markers",
                marker={
                    "symbol": "x",
                    "size": 9,
                    "color": pair.light.colors["muted"],
                },
                name="Incomplete composition",
                showlegend=False,
                visible=rank.rank == initial_rank,
                hovertemplate=(
                    "Profile: %{y}<br>"
                    f"Rank: {html.escape(rank.label)}<br>"
                    "Composition incomplete: at least one displayed "
                    "category is absent or unavailable, or no categories "
                    "were established. Any visible segments show only "
                    "established category values, not a complete profile total."
                    "<extra></extra>"
                ),
            )
        )
        trace_ranks.append(rank.rank)

    style_figure(
        figure,
        pair.light,
        f"Abundance ({comparison.units})",
        "Profile",
    )
    figure.update_layout(
        barmode="stack",
        height=max(360, 220 + len(labels) * 36),
        margin={"t": 90, "b": 70},
        updatemenus=[
            {
                "type": "dropdown",
                "active": rank_keys.index(initial_rank),
                "x": 0,
                "y": 1.12,
                "xanchor": "left",
                "yanchor": "bottom",
                "buttons": [
                    {
                        "label": html.escape(rank.label),
                        "method": "update",
                        "args": [
                            {
                                "visible": [
                                    trace_rank == rank.rank
                                    for trace_rank in trace_ranks
                                ],
                            },
                        ],
                    }
                    for rank in ranks
                ],
            }
        ],
    )
    figure.update_xaxes(rangemode="tozero")
    figure.update_yaxes(
        type="category",
        categoryorder="array",
        categoryarray=labels,
        autorange="reversed",
        automargin=True,
    )

    binding = bind_theme(
        pair,
        lambda theme: _trace_updates(theme, references),
        extra_layout=_selector_layout,
    )
    figure.update_layout(binding.light.layout)
    for trace, updates in zip(figure.data, binding.light.traces, strict=True):
        trace.update(updates)

    description = (
        "Rank-switching stacked taxonomy abundance chart for "
        f"{len(labels)} profiles in {comparison.units}, "
        f"with {len(ranks)} rank views. "
        "Established category values are displayed without normalization. "
        "Incomplete compositions are marked at baseline; "
        f"{incomplete_count} profile-rank views are incomplete."
    )
    return figure, description, binding
