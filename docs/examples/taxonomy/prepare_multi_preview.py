"""Prepare independently verified synthetic taxonomy comparison profiles.

These fixtures demonstrate presentation and missingness policies.
They are not measured biological samples.
"""

import hashlib
import json
from pathlib import Path

from coda_bio_plugin.taxonomy.verifier import (
    verify_taxonomy_abundance,
    verify_taxonomy_nodes,
)


def _compact(rows: tuple[tuple[str, ...], ...]) -> str:
    metadata = (
        "# schema_version=1.0\n"
        "# ranks=domain,phylum,genus\n"
        "# units=percent\n"
        "# denominator=supplied_features\n"
        "# completeness=complete\n"
    )
    header = ("feature_id", "domain", "phylum", "genus", "abundance")
    return metadata + "\n".join("\t".join(row) for row in (header, *rows)) + "\n"


def _residual_profile() -> str:
    metadata = (
        "# schema_version=1.0\n"
        "# ranks=domain,phylum,genus\n"
        "# units=percent\n"
        "# denominator=supplied_features\n"
        "# completeness=complete\n"
    )
    header = (
        "node_id",
        "parent_id",
        "node_kind",
        "rank",
        "name",
        "abundance",
        "value_kind",
        "feature_id",
    )
    rows = (
        (
            "root",
            "",
            "root",
            "",
            "All supplied records",
            "0",
            "direct",
            "",
        ),
        (
            "root",
            "",
            "root",
            "",
            "All supplied records",
            "100",
            "clade",
            "",
        ),
        (
            "bacteria",
            "root",
            "taxon",
            "domain",
            "Bacteria",
            "0",
            "direct",
            "",
        ),
        (
            "bacillota",
            "bacteria",
            "taxon",
            "phylum",
            "Bacillota",
            "60",
            "clade",
            "",
        ),
        (
            "bacillus",
            "bacillota",
            "taxon",
            "genus",
            "Bacillus",
            "0",
            "direct",
            "",
        ),
        (
            "feature-1",
            "bacillus",
            "feature",
            "",
            "residual-feature-1",
            "40",
            "direct",
            "residual-feature-1",
        ),
        (
            "pseudomonadota",
            "bacteria",
            "taxon",
            "phylum",
            "Pseudomonadota",
            "0",
            "direct",
            "",
        ),
        (
            "escherichia",
            "pseudomonadota",
            "taxon",
            "genus",
            "Escherichia",
            "0",
            "direct",
            "",
        ),
        (
            "feature-2",
            "escherichia",
            "feature",
            "",
            "residual-feature-2",
            "40",
            "direct",
            "residual-feature-2",
        ),
    )
    return metadata + "\n".join("\t".join(row) for row in (header, *rows)) + "\n"


def _verify(
    directory: Path,
    *,
    token: str,
    text: str,
    format_name: str,
) -> dict[str, object]:
    """Write and verify one fixture for the shared preview manifest."""
    filename = f"{token}.tsv"
    data = text.encode("utf-8")
    (directory / filename).write_bytes(data)

    if format_name == "bio.taxonomy_abundance":
        verification = verify_taxonomy_abundance(data, {})
    elif format_name == "bio.taxonomy_nodes":
        verification = verify_taxonomy_nodes(data, {})
    else:
        raise ValueError(f"Unsupported synthetic taxonomy format: {format_name!r}")

    return {
        "id": f"taxonomy-{token}",
        "type": f"org.example.taxonomy.{token}",
        "schema_version": "1.0",
        "path": filename,
        "format": format_name,
        "status": "complete",
        "module_id": None,
        "sha256": hashlib.sha256(data).hexdigest(),
        "verification": verification,
    }


def main() -> None:
    directory = Path(__file__).resolve().parent
    path = directory / "verified-manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))

    original = next(
        artifact
        for artifact in manifest["artifacts"]
        if artifact["type"] == "org.example.taxonomy"
    )

    fixtures = (
        (
            "coverage",
            "Synthetic varied coverage",
            "bio.taxonomy_abundance",
            _compact(
                (
                    ("coverage-1", "Bacteria", "Bacillota", "Bacillus", "40"),
                    (
                        "coverage-2",
                        "Bacteria",
                        "Pseudomonadota",
                        "Escherichia",
                        "30",
                    ),
                    (
                        "coverage-3",
                        "Bacteria",
                        "Actinomycetota",
                        "Streptomyces",
                        "15",
                    ),
                    (
                        "coverage-4",
                        "Bacteria",
                        "",
                        "Example genus with skipped phylum",
                        "10",
                    ),
                    ("coverage-5", "", "", "", "5"),
                    (
                        "coverage-6",
                        "Bacteria",
                        "Pseudomonadota",
                        "Pseudomonas",
                        "0",
                    ),
                )
            ),
        ),
        (
            "missing",
            "Synthetic missing abundance",
            "bio.taxonomy_abundance",
            _compact(
                (
                    ("missing-1", "Bacteria", "Bacillota", "Bacillus", "40"),
                    (
                        "missing-2",
                        "Bacteria",
                        "Pseudomonadota",
                        "Escherichia",
                        "",
                    ),
                    (
                        "missing-3",
                        "Bacteria",
                        "Actinomycetota",
                        "Streptomyces",
                        "15",
                    ),
                    (
                        "missing-4",
                        "Bacteria",
                        "",
                        "Example genus with skipped phylum",
                        "10",
                    ),
                    ("missing-5", "", "", "", "5"),
                    (
                        "missing-6",
                        "Bacteria",
                        "Pseudomonadota",
                        "Pseudomonas",
                        "0",
                    ),
                )
            ),
        ),
        (
            "residual",
            "Synthetic residual mass",
            "bio.taxonomy_nodes",
            _residual_profile(),
        ),
    )

    artifacts = [original]
    bindings = []
    for token, label, format_name, text in fixtures:
        artifacts.append(
            _verify(
                directory,
                token=token,
                text=text,
                format_name=format_name,
            )
        )
        bindings.append({"value": label, "token": token})

    # This script owns the comparison declarations and dimension roster.
    manifest["artifacts"] = artifacts
    manifest["dimensions"] = {"sample": bindings}
    path.write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
