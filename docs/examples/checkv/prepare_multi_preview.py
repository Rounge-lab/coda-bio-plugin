"""Add labelled replica bindings to the verified CheckV preview manifest.

Replicas reference the same verified report. They demonstrate presentation,
not independent biological samples or distinct CheckV evaluations.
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
        if artifact["type"] == "org.example.checkv"
    )

    bindings = [
        {"value": "Example replica A", "token": "replica-a"},
        {"value": "Example replica B", "token": "replica-b"},
        {"value": "Example replica C", "token": "replica-c"},
    ]

    replicas = []
    for binding in bindings:
        artifact = deepcopy(original)
        artifact["id"] = f"checkv-{binding['token']}"
        artifact["type"] = f"org.example.checkv.{binding['token']}"
        replicas.append(artifact)

    # This script owns the preview roster. Repeated runs are idempotent.
    manifest["artifacts"] = [original, *replicas]
    manifest["dimensions"] = {"sample": bindings}

    path.write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
