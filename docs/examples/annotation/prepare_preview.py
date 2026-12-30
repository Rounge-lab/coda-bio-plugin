"""Generate deterministic synthetic GenBank annotation preview records.

These records demonstrate annotation presentation, not measured biological
data or biologically validated gene models.
"""

from pathlib import Path

from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import (
    BeforePosition,
    CompoundLocation,
    SeqFeature,
    SimpleLocation,
)
from Bio.SeqRecord import SeqRecord


def _feature(
    location: SimpleLocation | CompoundLocation,
    feature_type: str,
    **qualifiers: list[str],
) -> SeqFeature:
    return SeqFeature(
        location=location,
        type=feature_type,
        qualifiers=qualifiers,
    )


def _primary_record() -> SeqRecord:
    record = SeqRecord(
        Seq("ACGT" * 3000),
        id="synthetic_circular.1",
        name="SYNTH_CIRC",
        description="Synthetic circular annotation presentation example",
    )
    record.annotations = {
        "molecule_type": "DNA",
        "topology": "circular",
        "organism": "Synthetic demonstration record",
        "date": "01-JAN-2000",
    }
    record.features = [
        _feature(
            SimpleLocation(0, 12000, strand=1),
            "source",
            organism=["Synthetic demonstration record"],
            mol_type=["genomic DNA"],
        ),
        _feature(
            SimpleLocation(400, 1600, strand=1),
            "CDS",
            locus_tag=["SYN_0001"],
            gene=["terL"],
            product=["Synthetic terminase large subunit"],
            function=["Packaging"],
            translation=["M" + "ACDEFGHIKLMNPQRSTVWY" * 24],
            note=[
                "Synthetic reported translation for presentation only; "
                "not derived from this fixture's nucleotide sequence."
            ],
        ),
        _feature(
            SimpleLocation(1800, 3000, strand=1),
            "CDS",
            locus_tag=["SYN_0002"],
            product=["Synthetic portal protein"],
            function=["Structural"],
        ),
        _feature(
            SimpleLocation(2700, 3900, strand=1),
            "CDS",
            locus_tag=["SYN_0003"],
            product=["Synthetic overlapping capsid protein"],
            function=["Structural"],
        ),
        _feature(
            SimpleLocation(4200, 5600, strand=-1),
            "CDS",
            locus_tag=["SYN_0004"],
            product=["Synthetic DNA polymerase"],
            function=["Replication"],
        ),
        _feature(
            SimpleLocation(5900, 6800, strand=-1),
            "CDS",
            locus_tag=["SYN_0005"],
            product=["Synthetic unclassified protein"],
            note=["No function qualifier is supplied."],
        ),
        _feature(
            SimpleLocation(BeforePosition(7100), 8200, strand=1),
            "CDS",
            locus_tag=["SYN_0006"],
            product=["Synthetic partial protein"],
            function=["Host interaction"],
            note=["The start endpoint is fuzzy."],
        ),
        _feature(
            SimpleLocation(8500, 8600, strand=-1),
            "tRNA",
            locus_tag=["SYN_RNA01"],
            product=["Synthetic tRNA"],
            function=["RNA"],
        ),
        _feature(
            SimpleLocation(8800, 9700, strand=None),
            "misc_feature",
            note=["Reported strand is unknown; glyph is nondirectional."],
        ),
        _feature(
            SimpleLocation(9900, 10800, strand=1),
            "CDS",
            locus_tag=["SYN_0007"],
            product=["Synthetic multifunctional protein"],
            function=["Replication", "Host interaction"],
        ),
        _feature(
            CompoundLocation(
                [
                    SimpleLocation(11300, 12000, strand=1),
                    SimpleLocation(0, 250, strand=1),
                ],
                operator="join",
            ),
            "CDS",
            locus_tag=["SYN_0008"],
            product=["Synthetic origin-spanning protein"],
            function=["Replication"],
            note=["One source feature with two location parts."],
        ),
        _feature(
            SimpleLocation(10300, 10300),
            "misc_feature",
            note=["Between-base site; retained in the table, not drawn."],
        ),
        _feature(
            SimpleLocation(20000, 20100, ref="REMOTE_DEMO.1"),
            "misc_feature",
            note=["Remote location; not in this record's coordinate system."],
        ),
    ]
    return record


def _secondary_record() -> SeqRecord:
    record = SeqRecord(
        Seq(None, length=6000),
        id="synthetic_linear.1",
        name="SYNTH_LINEAR",
        description="Synthetic linear record with undefined sequence content",
    )
    record.annotations = {
        "molecule_type": "DNA",
        "topology": "linear",
        "date": "01-JAN-2000",
    }
    record.features = [
        _feature(
            SimpleLocation(0, 6000),
            "source",
            mol_type=["genomic DNA"],
        ),
        _feature(
            SimpleLocation(200, 1400, strand=1),
            "CDS",
            locus_tag=["LIN_0001"],
            product=["Synthetic forward protein"],
        ),
        _feature(
            SimpleLocation(1600, 2900, strand=-1),
            "CDS",
            locus_tag=["LIN_0002"],
            product=["Synthetic reverse protein"],
            pseudo=[""],
        ),
        _feature(
            SimpleLocation(3300, 4500, strand=1),
            "rRNA",
            product=["Synthetic rRNA"],
        ),
    ]
    return record


def main() -> None:
    directory = Path(__file__).resolve().parent
    directory.mkdir(parents=True, exist_ok=True)

    with (directory / "annotations.gb").open(
        "w", encoding="utf-8", newline="\n"
    ) as handle:
        SeqIO.write(
            [_primary_record(), _secondary_record()],
            handle,
            "genbank",
        )

    # A deliberately labelled presentation variant, not an independent
    # biological sample. Record IDs remain unchanged across artifacts.
    variant = _primary_record()
    variant.description = (
        "Synthetic circular annotation presentation variant; "
        "not an independent biological sample"
    )
    variant.features = [
        feature
        for feature in variant.features
        if feature.qualifiers.get("locus_tag") != ["SYN_0003"]
    ]
    variant.features[1].qualifiers["note"].append(
        "This artifact is a synthetic presentation variant."
    )

    with (directory / "annotations-variant.gb").open(
        "w", encoding="utf-8", newline="\n"
    ) as handle:
        SeqIO.write([variant], handle, "genbank")


if __name__ == "__main__":
    main()
