"""QUAST table text preservation, scales, escaping, and numeric sorting."""

from types import SimpleNamespace
from typing import cast

import pytest
from workflow_coda.context import RenderContext

from coda_bio_plugin.quast import tables
from coda_bio_plugin.quast.parser import parse_quast


@pytest.fixture
def context(monkeypatch: pytest.MonkeyPatch) -> RenderContext:
    monkeypatch.setattr(tables, "_controls_bar", lambda context: "<div>Controls</div>")
    monkeypatch.setattr(tables, "_sort_icons_html", lambda context: "")
    return cast(
        RenderContext,
        SimpleNamespace(
            theme=SimpleNamespace(
                light=SimpleNamespace(series=("#112233", "#445566")),
                dark=SimpleNamespace(series=("#aabbcc", "#ddeeff")),
            )
        ),
    )


def test_report_transposes_and_preserves_every_assembly(
    context: RenderContext,
) -> None:
    report = parse_quast("Assembly\tB\tA\n# contigs\t10\t20\nGC (%)\t25.0\t50.0\n")
    markup = tables.report_table_html(context, report, report.rows)
    assert markup.count("<tr>") == 3
    assert markup.index(">B</span>") < markup.index(">A</span>")
    assert ">25.0</span>" in markup
    assert ">50.0</span>" in markup
    assert 'data-copy-rows="all"' in markup
    assert 'data-type="numeric"' in markup


def test_percentage_scale_is_fixed(context: RenderContext) -> None:
    report = parse_quast("Assembly\tA\nGC (%)\t25\n")
    markup = tables.report_table_html(context, report, report.rows)
    assert "width: 25%;" in markup


def test_nonpercentage_scale_uses_column_maximum(context: RenderContext) -> None:
    report = parse_quast("Assembly\tA\tB\n# contigs\t10\t20\n")
    markup = tables.report_table_html(context, report, report.rows)
    assert "width: 50%;" in markup
    assert "width: 100%;" in markup


def test_unavailable_numeric_column_uses_text_sorting(
    context: RenderContext,
) -> None:
    report = parse_quast("Assembly\tA\tB\nNGA50\t100\t-\n")
    markup = tables.report_table_html(context, report, report.rows)
    assert 'data-key="NGA50" data-type="text"' in markup
    assert ">-</span>" in markup


def test_compound_count_has_no_magnitude_bar(context: RenderContext) -> None:
    report = parse_quast("Assembly\tA\n# unaligned contigs\t933 + 18 part\n")
    markup = tables.report_table_html(context, report, report.rows)
    assert ">933 + 18 part</span>" in markup
    assert "coda-bio-quast__bar" not in markup


def test_zero_is_visible_and_all_zero_scale_has_no_bar(
    context: RenderContext,
) -> None:
    report = parse_quast("Assembly\tA\n# misassemblies\t0\n")
    markup = tables.report_table_html(context, report, report.rows)
    assert ">0</span>" in markup
    assert "coda-bio-quast__bar" not in markup


def test_table_escapes_labels_and_cell_text(context: RenderContext) -> None:
    report = parse_quast("Assembly\tA<script>\nFuture <metric>\t<value & text>\n")
    markup = tables.report_table_html(context, report, report.rows)
    assert "A&lt;script&gt;" in markup
    assert "Future &lt;metric&gt;" in markup
    assert "&lt;value &amp; text&gt;" in markup
    assert "<script>" not in markup


def test_summary_uses_global_not_column_scale(context: RenderContext) -> None:
    report = parse_quast(
        "Assemblies\tA\tB\nReference alpha\t10\t20\nReference beta\t5\t40\n",
        format="bio.quast_summary",
        metric="misassemblies",
    )
    markup = tables.summary_table_html(context, report)
    assert "opacity: 0.1625;" in markup  # 10 / 40 * 0.65
    assert "opacity: 0.325;" in markup  # 20 / 40 * 0.65
    assert "opacity: 0.65;" in markup
    assert "coda-bio-quast__heat" in markup


def test_summary_percentage_uses_fixed_scale(context: RenderContext) -> None:
    report = parse_quast(
        "Assemblies\tA\nReference\t25\n",
        format="bio.quast_summary",
        metric="genome_fraction",
    )
    markup = tables.summary_table_html(context, report)
    assert "opacity: 0.1625;" in markup


def test_all_unavailable_summary_has_no_shading(context: RenderContext) -> None:
    report = parse_quast(
        "Assemblies\tA\nReference\t-\n",
        format="bio.quast_summary",
        metric="nga50",
    )
    markup = tables.summary_table_html(context, report)
    assert ">-</span>" in markup
    assert "coda-bio-quast__heat" not in markup


def test_selection_preserves_producer_order() -> None:
    report = parse_quast("Assembly\tA\nN90\t10\n# contigs\t5\nN50\t100\n")
    rows = tables.selected_rows(report, lambda label: label.startswith("N"))
    assert [row.key for row in rows] == ["N90", "N50"]


def test_row_width_mismatch_is_rejected(context: RenderContext) -> None:
    with pytest.raises(ValueError, match="column count"):
        tables.decorated_table_html(
            context,
            (tables.Column("Assembly"),),
            ((),),
        )
