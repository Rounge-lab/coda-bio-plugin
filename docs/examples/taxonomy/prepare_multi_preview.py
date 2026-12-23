"""Add labelled replicas of a verified synthetic taxonomy composition.

Replicas demonstrate presentation, not independent biological samples.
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
        if artifact["type"] == "org.example.taxonomy"
    )

    bindings = [
        {"value": "Synthetic replica A", "token": "replica-a"},
        {"value": "Synthetic replica B", "token": "replica-b"},
        {"value": "Synthetic replica C", "token": "replica-c"},
    ]
    replicas = []
    for binding in bindings:
        artifact = deepcopy(original)
        artifact["id"] = f"taxonomy-{binding['token']}"
        artifact["type"] = f"org.example.taxonomy.{binding['token']}"
        replicas.append(artifact)

    manifest["artifacts"] = [original, *replicas]
    manifest["dimensions"] = {"sample": bindings}
    path.write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
