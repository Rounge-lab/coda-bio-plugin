"""Add explicitly labelled replica bindings to the verified preview manifest.

All replicas reference the same verified FastQC report. They demonstrate
multi-component presentation, not independent biological samples.
"""

import json
from copy import deepcopy
from pathlib import Path


def main() -> None:
    path = Path(__file__).with_name("verified-manifest.json")
    manifest = json.loads(path.read_text(encoding="utf-8"))

    original = next(
        artifact
        for artifact in manifest["artifacts"]
        if artifact["type"] == "org.example.fastqc"
    )

    bindings = [
        {"value": "Example replica A", "token": "replica-a"},
        {"value": "Example replica B", "token": "replica-b"},
        {"value": "Example replica C", "token": "replica-c"},
    ]
    replicas = []
    for binding in bindings:
        artifact = deepcopy(original)
        artifact["id"] = f"fastqc-{binding['token']}"
        artifact["type"] = f"org.example.fastqc.{binding['token']}"
        replicas.append(artifact)

    # This script owns the example manifest's replica declarations.
    # Repeated preview builds produce the same roster.
    manifest["artifacts"] = [original, *replicas]
    manifest["dimensions"] = {"sample": bindings}

    path.write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
