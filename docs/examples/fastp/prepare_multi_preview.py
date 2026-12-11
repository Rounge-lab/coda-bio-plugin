"""Prepare verified synthetic fastp variants for the documentation preview.

These variants demonstrate component presentation and edge cases. They are
not independent biological samples or outputs from additional fastp runs.
"""

import json
import subprocess
from copy import deepcopy
from pathlib import Path

READ_SECTIONS = (
    "read1_before_filtering",
    "read2_before_filtering",
    "read1_after_filtering",
    "read2_after_filtering",
)


def prepare_variant(
    source: dict,
    *,
    index: int,
    cycles: int,
) -> dict:
    """Create deterministic presentation variants of the example report."""
    report = deepcopy(source)
    report["command"] = "Synthetic documentation preview; not a fastp execution."
    report["duplication"]["rate"] = (0.02, 0.12, 0.25)[index]

    # Retain different supplied curve lengths without padding missing tails.
    for section in READ_SECTIONS:
        read = report[section]
        read["total_cycles"] = cycles
        for curves in ("quality_curves", "content_curves"):
            for name, values in read[curves].items():
                read[curves][name] = values[:cycles]

        for name, values in read["quality_curves"].items():
            read["quality_curves"][name] = [
                round(max(0, value - index * 2), 4) for value in values
            ]

    # Move reads between outcomes while preserving their total.
    transferred = index * 20_000
    report["filtering_result"]["passed_filter_reads"] -= transferred
    report["filtering_result"]["low_quality_reads"] += transferred
    report["summary"]["after_filtering"]["total_reads"] -= transferred

    # These are illustrative, not recomputed sequencing summaries.
    histogram = report["insert_size"]["histogram"]
    shift = index * 15
    report["insert_size"]["histogram"] = [0] * shift + histogram
    report["insert_size"]["peak"] += shift

    if index == 1:
        # Omitted differs from the explicitly reported zero in variant A.
        report["filtering_result"].pop("too_long_reads", None)
    elif index == 2:
        # Demonstrate a missing optional section and an empty histogram.
        report.pop("duplication", None)
        report["insert_size"]["histogram"] = []

    return report


def main() -> None:
    directory = Path(__file__).resolve().parent
    manifest_path = directory / "verified-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    source = json.loads((directory / "fastp.json").read_text(encoding="utf-8"))

    original = next(
        artifact
        for artifact in manifest["artifacts"]
        if artifact["type"] == "org.example.fastp"
    )
    bindings = [
        {"value": "Synthetic variant A", "token": "variant-a"},
        {"value": "Synthetic variant B", "token": "variant-b"},
        {"value": "Synthetic variant C", "token": "variant-c"},
    ]
    artifacts = [original]

    for index, (binding, cycles) in enumerate(
        zip(bindings, (251, 180, 120), strict=True)
    ):
        token = binding["token"]
        filename = f"fastp-{token}.json"
        report = prepare_variant(source, index=index, cycles=cycles)
        (directory / filename).write_text(
            json.dumps(report, indent=2) + "\n",
            encoding="utf-8",
        )

        verification_path = directory / f"verified-{token}.json"
        # Avoid retaining declarations from an earlier preparation run.
        verification_path.unlink(missing_ok=True)
        try:
            subprocess.run(
                [
                    "workflow-coda",
                    "verify",
                    verification_path.name,
                    filename,
                    "--id",
                    f"fastp-{token}",
                    "--type",
                    f"org.example.fastp.{token}",
                    "--format",
                    "bio.fastp",
                    "--schema-version",
                    "1.0",
                    "--producer-name",
                    "Synthetic fastp documentation preview",
                    "--producer-version",
                    "1.0",
                ],
                cwd=directory,
                check=True,
            )
            verified = json.loads(verification_path.read_text(encoding="utf-8"))
            artifacts.extend(verified["artifacts"])
        finally:
            verification_path.unlink(missing_ok=True)

    # This script owns the preview cohort; repeated runs retain the same roster.
    manifest["artifacts"] = artifacts
    manifest["dimensions"] = {"sample": bindings}
    manifest_path.write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
