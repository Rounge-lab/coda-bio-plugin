"""The bio wrapper around workflow-coda's public table renderer."""

from unittest.mock import Mock

import pytest
from workflow_coda.context import RenderContext
from workflow_coda.icons import IconLibrary, IconSource

from coda_bio_plugin.shared.tables import table_html


@pytest.fixture
def context() -> RenderContext:
    return RenderContext(
        store=Mock(),
        icons=IconLibrary((IconSource.for_plugin("core", "workflow_coda.core"),)),
    )


def test_no_headers_preserves_empty_outcome(context: RenderContext) -> None:
    assert (
        table_html(
            context,
            (),
            (),
            artifact_type="bio.example",
        )
        == ""
    )


def test_row_width_mismatch_is_rejected(context: RenderContext) -> None:
    with pytest.raises(ValueError, match="every row must match the column count"):
        table_html(
            context,
            ("sample", "depth"),
            (("S1",),),
            artifact_type="bio.example",
        )


def test_rounding_preserves_source_text_and_exact_sort_order(
    context: RenderContext,
) -> None:
    body = table_html(
        context,
        ("depth",),
        (("10.14",), ("10.11",), ("10",)),
        artifact_type="bio.example",
        round_digits=1,
    )

    # Two distinct source numbers have the same rounded display.
    assert body.count('<span class="coda-table__value">10.1</span>') == 2
    assert '<span class="coda-table__value">10.0</span>' in body
    assert 'data-raw="10.14" data-sort-rank="2"' in body
    assert 'data-raw="10.11" data-sort-rank="1"' in body
    assert 'data-raw="10" data-sort-rank="0"' in body


def test_disabled_rounding_preserves_source_whitespace(
    context: RenderContext,
) -> None:
    body = table_html(
        context,
        ("depth",),
        ((" 10.125 ",),),
        artifact_type="bio.example",
    )

    assert 'data-raw=" 10.125 " data-sort-rank="0"' in body
    assert '<span class="coda-table__value"> 10.125 </span>' in body


def test_literal_na_tokens_remain_text(context: RenderContext) -> None:
    body = table_html(
        context,
        ("value",),
        (("NA",), ("None",), ("10",)),
        artifact_type="bio.example",
    )

    assert 'data-key="value" data-type="text"' in body
    assert 'data-raw="NA"' in body
    assert 'data-raw="None"' in body
    assert "data-missing" not in body
    assert "data-sort-rank" not in body


def test_whitespace_only_cells_are_missing_without_losing_source_text(
    context: RenderContext,
) -> None:
    body = table_html(
        context,
        ("depth",),
        (("10",), (" \t ",)),
        artifact_type="bio.example",
    )

    assert 'data-key="depth" data-type="numeric"' in body
    assert 'data-raw="10" data-sort-rank="0"' in body
    assert 'data-raw=" \t " data-missing="true"' in body
    assert '<span class="coda-table__value"> \t </span>' in body


def test_viewport_policy_never_truncates_rows(context: RenderContext) -> None:
    body = table_html(
        context,
        ("sample",),
        (("S1",), ("S2",), ("S3",)),
        artifact_type="bio.example",
        max_visible_rows=1,
        copy_rows="visible",
    )

    assert (
        '<div class="coda-table" data-copy-rows="visible" data-max-visible-rows="1">'
    ) in body
    assert body.count("<tr>") == 4  # Header plus all three body rows.
    for sample in ("S1", "S2", "S3"):
        assert f'<span class="coda-table__value">{sample}</span>' in body


def test_labels_and_source_values_are_escaped(context: RenderContext) -> None:
    body = table_html(
        context,
        ('Label <&"',),
        (('<script>alert("x")</script>&',),),
        artifact_type="bio.example",
    )

    assert 'data-key="Label &lt;&amp;&quot;"' in body
    assert 'data-raw="&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;&amp;"' in body
    assert (
        '<span class="coda-table__value">'
        "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;&amp;</span>"
    ) in body
    assert "<script>" not in body


@pytest.mark.parametrize("maximum", [True, 0, -1, 1.5])
def test_invalid_viewport_limit_is_rejected(
    context: RenderContext,
    maximum: object,
) -> None:
    with pytest.raises(ValueError, match="max_visible_rows"):
        table_html(
            context,
            ("sample",),
            (("S1",),),
            artifact_type="bio.example",
            max_visible_rows=maximum,  # type: ignore[arg-type]
        )


def test_invalid_copy_policy_is_rejected(context: RenderContext) -> None:
    with pytest.raises(ValueError, match="copy_rows"):
        table_html(
            context,
            ("sample",),
            (("S1",),),
            artifact_type="bio.example",
            copy_rows="invalid",
        )
