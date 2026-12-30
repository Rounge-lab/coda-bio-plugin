"""Literal annotation identifiers and complete qualifier values."""

from types import SimpleNamespace
from typing import cast

from Bio.Seq import Seq
from Bio.SeqFeature import SeqFeature, SimpleLocation
from Bio.SeqRecord import SeqRecord
from workflow_coda.context import RenderContext
from workflow_coda.theme import DEFAULT_THEME_PAIR

from coda_bio_plugin.annotation.model import (
    AnnotatedFeature,
    AnnotatedRecord,
    AnnotationCollection,
)
from coda_bio_plugin.annotation.tables import (
    feature_table_html,
    overview_table_html,
)
from coda_bio_plugin.shared.rendering import TablePolicy


def context() -> RenderContext:
    return cast(
        RenderContext,
        SimpleNamespace(
            theme=DEFAULT_THEME_PAIR,
            icons=SimpleNamespace(
                load=lambda _name: SimpleNamespace(markup="<svg></svg>")
            ),
        ),
    )


def record() -> AnnotatedRecord:
    source = SeqRecord(
        Seq("A" * 100),
        id="001",
        description="<record>",
    )
    feature = AnnotatedFeature(
        1,
        SeqFeature(
            SimpleLocation(10, 20, strand=1),
            type="CDS",
            qualifiers={
                "locus_tag": ["0007"],
                "product": ["<capsid>", "second product"],
                "pseudo": [""],
            },
        ),
    )
    return AnnotatedRecord(1, source, (feature,))


def test_overview_escapes_description_and_retains_id() -> None:
    markup = overview_table_html(
        context(), AnnotationCollection((record(),)), TablePolicy()
    )
    assert "001" in markup
    assert "&lt;record&gt;" in markup
    assert "<record>" not in markup
    assert "Not supplied" in markup


def test_complete_qualifiers_and_empty_presence_values() -> None:
    markup = feature_table_html(
        context(),
        (record(),),
        TablePolicy(max_visible_rows=1, copy_rows="all"),
    )
    assert "0007" in markup
    assert "&lt;capsid&gt;" in markup
    assert "<capsid>" not in markup
    assert "second product" in markup
    assert "pseudo" in markup
    assert "Empty value" in markup
    assert "11..20" in markup
    assert "Complete reported qualifier values" in markup
