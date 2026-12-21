"""Multi-fastp table policies, magnitude scales, and missingness."""

from unittest.mock import Mock

import pytest
from workflow_coda.context import RenderContext
from workflow_coda.icons import IconLibrary, IconSource

from coda_bio_plugin.fastp import multi_tables as tables
from coda_bio_plugin.fastp.multi_parameters import FastpMultiRenderSpec
from coda_bio_plugin.shared.multi_parameters import MultiRenderSpec


@pytest.fixture
def context() -> RenderContext:
    return RenderContext(
        store=Mock(),
        icons=IconLibrary((IconSource.for_plugin("core", "workflow_coda.core"),)),
    )


def spec(
    *,
    maximum: int | None = None,
    copy_rows: str = "all",
    round_digits: int | None = None,
) -> FastpMultiRenderSpec:
    return FastpMultiRenderSpec(
        selection=MultiRenderSpec(
            dimension="sample",
            samples=(),
            caption=None,
            include_table=False,
            max_visible_rows=maximum,
            copy_rows=copy_rows,
            round_digits=round_digits,
        ),
        section=None,
    )


def test_default_table_policy(context: RenderContext) -> None:
    markup = tables.decorated_table_html(
        context,
        (tables.Column("Sample", force_text=True),),
        ((tables.Cell("A"),),),
        spec(),
    )
    assert 'data-copy-rows="all"' in markup
    assert "data-max-visible-rows" not in markup


def test_restricted_viewport_keeps_all_rows(context: RenderContext) -> None:
    markup = tables.decorated_table_html(
        context,
        (tables.Column("Sample", force_text=True),),
        ((tables.Cell("A"),), (tables.Cell("B"),)),
        spec(maximum=1, copy_rows="visible"),
    )
    assert 'data-copy-rows="visible"' in markup
    assert 'data-max-visible-rows="1"' in markup
    assert ">A</span>" in markup
    assert ">B</span>" in markup
    assert markup.count("<tr>") == 3


def test_percentage_bar_uses_fixed_scale(context: RenderContext) -> None:
    markup = tables.decorated_table_html(
        context,
        (tables.Column("Rate", bars=True, maximum=100),),
        ((tables.Cell("25.0", 25.0),),),
        spec(),
    )
    assert "--coda-table-fraction: 0.25;" in markup
    assert 'data-type="numeric"' in markup


def test_count_bars_use_column_maximum(context: RenderContext) -> None:
    markup = tables.decorated_table_html(
        context,
        (tables.Column("Reads", bars=True),),
        ((tables.Cell("10", 10),), (tables.Cell("20", 20),)),
        spec(),
    )
    assert "--coda-table-fraction: 0.5;" in markup
    assert "--coda-table-fraction: 1;" in markup


def test_unavailable_values_retain_numeric_sorting(context: RenderContext) -> None:
    markup = tables.decorated_table_html(
        context,
        (tables.Column("Rate", bars=True, maximum=100),),
        ((tables.Cell("10", 10),), (tables.Cell("Unavailable"),)),
        spec(),
    )
    assert 'data-type="numeric"' in markup
    assert 'data-raw="Unavailable" data-missing="true"' in markup
    assert markup.count('class="coda-table__decoration"') == 1
    assert ">Unavailable</span>" in markup


def test_all_zero_column_has_zero_magnitude(context: RenderContext) -> None:
    markup = tables.decorated_table_html(
        context,
        (tables.Column("Reads", bars=True),),
        ((tables.Cell("0", 0),),),
        spec(),
    )
    assert ">0</span>" in markup
    assert "--coda-table-fraction: 0;" in markup
    assert markup.count('class="coda-table__decoration"') == 1


def test_text_is_escaped(context: RenderContext) -> None:
    markup = tables.decorated_table_html(
        context,
        (tables.Column("<measure>"),),
        ((tables.Cell("<script>&"),),),
        spec(),
    )
    assert "&lt;measure&gt;" in markup
    assert "&lt;script&gt;&amp;" in markup
    assert "<script>" not in markup


def test_row_width_mismatch(context: RenderContext) -> None:
    with pytest.raises(ValueError, match="column count"):
        tables.decorated_table_html(
            context,
            (tables.Column("Sample", force_text=True),),
            ((),),
            spec(),
        )


@pytest.mark.parametrize(
    ("digits", "expected"),
    [
        (None, "12.3456"),
        (0, "12"),
        (2, "12.35"),
    ],
)
def test_rounding_changes_only_numeric_display(
    context: RenderContext,
    digits: int | None,
    expected: str,
) -> None:
    markup = tables.decorated_table_html(
        context,
        (
            tables.Column("Sample", force_text=True),
            tables.Column("Rate", bars=True, maximum=100),
            tables.Column("Reads"),
            tables.Column("Availability", force_text=True),
        ),
        (
            (
                tables.Cell("1.20"),
                tables.Cell("12.3456", 12.3456),
                tables.Cell("12345", 12345),
                tables.Cell("Unavailable"),
            ),
        ),
        spec(round_digits=digits),
    )

    assert f">{expected}</span>" in markup
    assert ">1.20</span>" in markup
    expected_reads = "12345" if digits is None else f"{12345:.{digits}f}"
    assert f">{expected_reads}</span>" in markup
    assert ">Unavailable</span>" in markup
    assert "--coda-table-fraction: 0.123456;" in markup


def test_plain_table_forwards_rounding(
    context: RenderContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    renderer = Mock(return_value="<table>rounded</table>")
    monkeypatch.setattr(tables, "table_html", renderer)

    headers = ("Value",)
    rows = (("12.3456",),)

    markup = tables.plain_table_html(
        context,
        headers,
        rows,
        spec(round_digits=2),
    )

    assert markup == "<table>rounded</table>"
    renderer.assert_called_once_with(
        context,
        headers,
        rows,
        artifact_type="bio.fastp",
        max_visible_rows=None,
        copy_rows="all",
        round_digits=2,
    )


def test_numeric_metadata_is_sorted_and_rounded_without_decoration(
    context: RenderContext,
) -> None:
    markup = tables.decorated_table_html(
        context,
        (
            tables.Column("Sample", force_text=True),
            tables.Column("Reported peak (bp)"),
        ),
        ((tables.Cell("1.20"), tables.Cell("12.3456", 12.3456)),),
        spec(round_digits=2),
    )

    assert 'data-key="Sample" data-type="text"' in markup
    assert 'data-key="Reported peak (bp)" data-type="numeric"' in markup
    assert ">1.20</span>" in markup
    assert ">12.35</span>" in markup
    assert 'data-raw="12.3456" data-sort-rank="0"' in markup
    assert 'class="coda-table__decoration"' not in markup


def test_all_unavailable_percentage_has_no_invalid_maximum(
    context: RenderContext,
) -> None:
    markup = tables.decorated_table_html(
        context,
        (tables.Column("Rate", bars=True, maximum=100),),
        ((tables.Cell("Unavailable"),),),
        spec(),
    )

    assert 'data-raw="Unavailable" data-missing="true"' in markup
    assert 'class="coda-table__decoration"' not in markup
