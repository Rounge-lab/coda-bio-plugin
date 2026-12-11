"""Generate and verify explicitly synthetic QUAST preview artifacts.

These fixtures demonstrate presentation and format handling. They are not
outputs from a biological QUAST run. Each artifact is independently verified.
"""

import hashlib
import json
from pathlib import Path

from coda_bio_plugin.quast.verifier import QUAST_VERIFIERS

ROOT = Path(__file__).resolve().parent

ASSEMBLIES = ("Demo assembly A", "Demo assembly B", "Demo assembly C")

REPORT_ROWS = (
    ("# contigs (>= 0 bp)", "140", "220", "90"),
    ("# contigs (>= 1000 bp)", "100", "160", "70"),
    ("# contigs (>= 5000 bp)", "60", "80", "50"),
    ("Total length (>= 0 bp)", "5200000", "4800000", "5600000"),
    ("Total length (>= 1000 bp)", "5100000", "4650000", "5500000"),
    ("Total length (>= 5000 bp)", "4900000", "4300000", "5300000"),
    ("# contigs", "100", "160", "70"),
    ("Largest contig", "420000", "280000", "650000"),
    ("Total length", "5100000", "4650000", "5500000"),
    ("GC (%)", "42.5", "39.8", "46.2"),
    ("Reference length", "6000000", "6000000", "6000000"),
    ("Reference GC (%)", "44.0", "44.0", "44.0"),
    ("N50", "180000", "95000", "260000"),
    ("N90", "18000", "9000", "30000"),
    ("NG50", "140000", "65000", "230000"),
    ("auN", "210000.5", "120000.0", "340000.2"),
    ("auNG", "178500.4", "93000.0", "311666.8"),
    ("L50", "9", "17", "6"),
    ("L90", "45", "92", "30"),
    ("# misassemblies", "5", "12", "0"),
    ("# misassembled contigs", "4", "9", "0"),
    ("Misassembled contigs length", "240000", "530000", "0"),
    ("# local misassemblies", "3", "8", "0"),
    ("# scaffold gap ext. mis.", "0", "0", "0"),
    ("# scaffold gap loc. mis.", "0", "0", "0"),
    ("# unaligned mis. contigs", "1", "2", "0"),
    ("# unaligned contigs", "8 + 5 part", "20 + 10 part", "2 + 3 part"),
    ("Unaligned length", "150000", "400000", "50000"),
    ("Genome fraction (%)", "80.0", "69.0", "90.0"),
    ("Duplication ratio", "1.031", "1.027", "1.009"),
    ("# N's per 100 kbp", "0.00", "15.00", "0.00"),
    ("# mismatches per 100 kbp", "120.00", "340.00", "45.00"),
    ("# indels per 100 kbp", "12.00", "28.00", "4.00"),
    ("Largest alignment", "400000", "260000", "640000"),
    ("Total aligned length", "4950000", "4250000", "5450000"),
    ("NA50", "160000", "75000", "250000"),
    ("NGA50", "125000", "-", "220000"),
    ("NA90", "15000", "-", "28000"),
    ("NGA90", "-", "-", "15000"),
    ("auNA", "185000.0", "98000.0", "330000.0"),
    ("auNGA", "157250.0", "75950.0", "302500.0"),
    ("LA50", "11", "21", "7"),
    ("LGA50", "15", "-", "9"),
)

MISASSEMBLY_ROWS = (
    ("# misassemblies", "5", "12", "0"),
    ("  # contig misassemblies", "5", "12", "0"),
    ("    # c. relocations", "2", "4", "0"),
    ("    # c. translocations", "2", "6", "0"),
    ("    # c. inversions", "1", "2", "0"),
    ("    # c. interspecies translocations", "0", "0", "0"),
    ("  # scaffold misassemblies", "0", "0", "0"),
    ("# misassembled contigs", "4", "9", "0"),
    ("Misassembled contigs length", "240000", "530000", "0"),
    ("# possibly misassembled contigs", "2", "5", "0"),
    ("    # possible misassemblies", "3", "8", "0"),
    ("# local misassemblies", "3", "8", "0"),
    ("# unaligned mis. contigs", "1", "2", "0"),
    ("# mismatches", "5940", "14450", "2453"),
    ("# indels", "594", "1190", "218"),
    ("    # indels (<= 5 bp)", "550", "1100", "200"),
    ("    # indels (> 5 bp)", "44", "90", "18"),
    ("Indels length", "1800", "4100", "650"),
)

UNALIGNED_ROWS = (
    ("# fully unaligned contigs", "8", "20", "2"),
    ("Fully unaligned length", "100000", "280000", "20000"),
    ("# partially unaligned contigs", "5", "10", "3"),
    ("Partially unaligned length", "50000", "120000", "30000"),
    ("# N's", "0", "698", "0"),
)

REFERENCE_FREE_ROWS = tuple(
    row
    for row in REPORT_ROWS
    if row[0]
    in {
        "# contigs",
        "Largest contig",
        "Total length",
        "GC (%)",
        "N50",
        "N90",
        "auN",
        "L50",
        "L90",
        "# N's per 100 kbp",
    }
)

SUMMARY_ROWS = {
    "genome_fraction": (
        ("Synthetic reference alpha", "80.0", "69.0", "90.0"),
        ("Synthetic reference beta", "35.0", "0.0", "65.0"),
        ("Synthetic reference gamma", "-", "22.0", "48.0"),
    ),
    "nga50": (
        ("Synthetic reference alpha", "-", "-", "-"),
        ("Synthetic reference beta", "-", "-", "-"),
        ("Synthetic reference gamma", "-", "-", "-"),
    ),
    "misassemblies": (
        ("Synthetic reference alpha", "5", "12", "0"),
        ("Synthetic reference beta", "2", "0", "4"),
        ("Synthetic reference gamma", "-", "3", "1"),
    ),
    "mismatches_per_100_kbp": (
        ("Synthetic reference alpha", "120.00", "340.00", "45.00"),
        ("Synthetic reference beta", "85.00", "0.00", "160.00"),
        ("Synthetic reference gamma", "-", "210.00", "95.00"),
    ),
}


def write_tsv(
    filename: str,
    header: str,
    rows: tuple[tuple[str, ...], ...],
) -> Path:
    """Write deterministic UTF-8 TSV bytes with literal producer-style cells."""
    lines = [
        "\t".join((header, *ASSEMBLIES)),
        *("\t".join(row) for row in rows),
    ]
    path = ROOT / filename
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    return path


def main() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    verifiers = {item.format: item for item in QUAST_VERIFIERS}
    artifacts = []

    inputs = [
        (
            "report",
            "org.example.quast.report",
            "report.tsv",
            "bio.quast_report",
            REPORT_ROWS,
            None,
        ),
        (
            "misassemblies",
            "org.example.quast.misassemblies",
            "misassemblies_report.tsv",
            "bio.quast_misassemblies_report",
            MISASSEMBLY_ROWS,
            None,
        ),
        (
            "unaligned",
            "org.example.quast.unaligned",
            "unaligned_report.tsv",
            "bio.quast_unaligned_report",
            UNALIGNED_ROWS,
            None,
        ),
        (
            "reference-free",
            "org.example.quast.reference_free",
            "reference_free_report.tsv",
            "bio.quast_report",
            REFERENCE_FREE_ROWS,
            None,
        ),
        *(
            (
                f"summary-{metric}",
                f"org.example.quast.summary.{metric}",
                f"summary_{metric}.tsv",
                "bio.quast_summary",
                rows,
                metric,
            )
            for metric, rows in SUMMARY_ROWS.items()
        ),
    ]

    for id_, type_, filename, format_, rows, metric in inputs:
        path = write_tsv(
            filename,
            "Assemblies" if metric is not None else "Assembly",
            rows,
        )
        data = path.read_bytes()
        criteria = {"metric": metric} if metric is not None else {}
        record = verifiers[format_].verify(data, criteria)
        artifacts.append(
            {
                "id": id_,
                "type": type_,
                "schema_version": "1.0",
                "path": filename,
                "format": format_,
                "status": "complete",
                "module_id": None,
                "sha256": hashlib.sha256(data).hexdigest(),
                "verification": record,
            }
        )

    manifest = {
        "schema_version": "0.5.0",
        "producer": {
            "name": "Synthetic QUAST component preview",
            "version": "1.0",
            "run_id": None,
        },
        "artifacts": artifacts,
        "dimensions": {},
    }
    (ROOT / "verified-manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
