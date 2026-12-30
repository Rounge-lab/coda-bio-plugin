"""Record inventories and complete source-feature tables."""

import json
from dataclasses import dataclass, field

from workflow_coda.context import RenderContext
from workflow_coda.core.table_parameters import TableValuePolicy
from workflow_coda.core.table_rendering import (
    TableColumn,
    table_html,
)
from workflow_coda.core.table_rendering import (
    TablePolicy as CoreTablePolicy,
)

from ..shared.rendering import TablePolicy, disclosure_html
from .grouping import strand_label
from .locations import format_location
from .model import AnnotatedRecord, AnnotationCollection, AnnotationDiagnostic

RNA_TYPES = frozenset({"tRNA", "rRNA", "ncRNA", "tmRNA"})


@dataclass(frozen=True, slots=True)
class TableProvenance:
    """Presentation labels for retained source objects, without rewriting IDs."""

    dimension: str
    records: dict[int, str] = field(default_factory=dict)
    diagnostics: dict[int, str] = field(default_factory=dict)

    def columns(self) -> tuple[TableColumn, ...]:
        return (
            TableColumn(
                f"Dimension: {self.dimension}",
                force_text=True,
            ),
        )

    def record_prefix(self, record: AnnotatedRecord) -> tuple[str, ...]:
        return (self.records[id(record)],)

    def diagnostic_prefix(
        self,
        diagnostic: AnnotationDiagnostic,
    ) -> tuple[str, ...]:
        return (self.diagnostics[id(diagnostic)],)


def _table(
    context: RenderContext,
    columns: tuple[TableColumn, ...],
    rows: tuple[tuple[str, ...], ...],
    policy: TablePolicy,
) -> str:
    return table_html(
        context,
        columns,
        rows,
        policy=CoreTablePolicy(
            values=TableValuePolicy(keep_default_na=False),
            max_visible_rows=policy.max_visible_rows,
            copy_rows=policy.copy_rows,
        ),
    )


def overview_table_html(
    context: RenderContext,
    collection: AnnotationCollection,
    policy: TablePolicy,
    *,
    provenance: TableProvenance | None = None,
) -> str:
    """Inventory every record, counting source features rather than parts."""
    columns = (
        *(provenance.columns() if provenance else ()),
        TableColumn("Record ID", force_text=True),
        TableColumn("Description", force_text=True),
        TableColumn("Length (bp)"),
        TableColumn("Topology", force_text=True),
        TableColumn("CDS"),
        TableColumn("tRNA"),
        TableColumn("rRNA"),
        TableColumn("Other features"),
    )
    rows: list[tuple[str, ...]] = []
    for record in collection.records:
        counts = record.feature_counts
        other = sum(
            count
            for name, count in counts.items()
            if name not in {"source", "CDS", "tRNA", "rRNA"}
        )
        rows.append(
            (
                *(provenance.record_prefix(record) if provenance else ()),
                record.id,
                record.description,
                str(record.length),
                record.topology.capitalize(),
                str(counts["CDS"]),
                str(counts["tRNA"]),
                str(counts["rRNA"]),
                str(other),
            )
        )
    return _table(context, columns, tuple(rows), policy)


def overview_details_html(
    context: RenderContext,
    collection: AnnotationCollection,
    policy: TablePolicy,
    *,
    provenance: TableProvenance | None = None,
) -> str:
    """Show record metadata, every feature-type count, and parser notices."""
    metadata = _table(
        context,
        (
            *(provenance.columns() if provenance else ()),
            TableColumn("Record ID", force_text=True),
            TableColumn("Source record index"),
            TableColumn("Name", force_text=True),
            TableColumn("Molecule type", force_text=True),
            TableColumn("Sequence content", force_text=True),
        ),
        tuple(
            (
                *(provenance.record_prefix(record) if provenance else ()),
                record.id,
                str(record.source_index),
                record.name,
                str(record.source.annotations.get("molecule_type", "Not supplied")),
                "Fully defined" if record.sequence_available else "Not fully defined",
            )
            for record in collection.records
        ),
        policy,
    )
    counts = _table(
        context,
        (
            *(provenance.columns() if provenance else ()),
            TableColumn("Record ID", force_text=True),
            TableColumn("Feature type", force_text=True),
            TableColumn("Source feature count"),
        ),
        tuple(
            (
                *(provenance.record_prefix(record) if provenance else ()),
                record.id,
                feature_type,
                str(count),
            )
            for record in collection.records
            for feature_type, count in record.feature_counts.items()
        ),
        policy,
    )
    diagnostics = ""
    if collection.diagnostics:
        diagnostics = _table(
            context,
            (
                *(provenance.columns() if provenance else ()),
                TableColumn("Source record index"),
                TableColumn("Parser diagnostic", force_text=True),
            ),
            tuple(
                (
                    *(provenance.diagnostic_prefix(diagnostic) if provenance else ()),
                    (
                        str(diagnostic.record_index)
                        if diagnostic.record_index is not None
                        else ""
                    ),
                    diagnostic.message,
                )
                for diagnostic in collection.diagnostics
            ),
            policy,
        )

    return disclosure_html(
        context,
        "Record metadata and annotation details",
        metadata + counts + diagnostics,
        namespace="coda-bio",
    )


def feature_table_html(
    context: RenderContext,
    records: tuple[AnnotatedRecord, ...],
    policy: TablePolicy,
    *,
    provenance: TableProvenance | None = None,
) -> str:
    """Display every source feature and retain complete qualifier values."""
    columns = (
        *(provenance.columns() if provenance else ()),
        TableColumn("Record ID", force_text=True),
        TableColumn("Source feature index"),
        TableColumn("Type", force_text=True),
        TableColumn("Location", force_text=True),
        TableColumn("Strand", force_text=True),
        TableColumn("Locus tag", force_text=True),
        TableColumn("Gene", force_text=True),
        TableColumn("Product", force_text=True),
        TableColumn("Function", force_text=True),
    )
    rows = tuple(
        (
            *(provenance.record_prefix(record) if provenance else ()),
            record.id,
            str(feature.source_index),
            feature.type,
            format_location(feature, record.length),
            strand_label(feature),
            *(
                json.dumps(feature.qualifier_values(key), ensure_ascii=False)
                if key in feature.source.qualifiers
                else ""
                for key in ("locus_tag", "gene", "product", "function")
            ),
        )
        for record in records
        for feature in record.features
    )
    summary = _table(context, columns, rows, policy)

    qualifier_rows: list[tuple[str, ...]] = []
    for record in records:
        for feature in record.features:
            for key, values in feature.source.qualifiers.items():
                if not values:
                    qualifier_rows.append(
                        (
                            *(provenance.record_prefix(record) if provenance else ()),
                            record.id,
                            str(feature.source_index),
                            key,
                            "",
                            "",
                            "Present with no values",
                        )
                    )
                for index, value in enumerate(values, start=1):
                    qualifier_rows.append(
                        (
                            *(provenance.record_prefix(record) if provenance else ()),
                            record.id,
                            str(feature.source_index),
                            key,
                            str(index),
                            value,
                            "Empty value" if value == "" else "Supplied value",
                        )
                    )

    qualifiers = _table(
        context,
        (
            *(provenance.columns() if provenance else ()),
            TableColumn("Record ID", force_text=True),
            TableColumn("Source feature index"),
            TableColumn("Qualifier", force_text=True),
            TableColumn("Value index"),
            TableColumn("Value", force_text=True),
            TableColumn("Value state", force_text=True),
        ),
        tuple(qualifier_rows),
        policy,
    )
    return summary + disclosure_html(
        context,
        "Complete reported qualifier values",
        qualifiers,
        namespace="coda-bio",
    )
