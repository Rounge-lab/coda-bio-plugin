"""Add dimension bindings to independently verified annotation fixtures.

These artifacts are synthetic presentation examples, not independent
biological samples. Each declaration retains its own verified file metadata.
"""

import json
from copy import deepcopy
from pathlib import Path


def main() -> None:
    directory = Path(__file__).resolve().parent
    path = directory / "verified-manifest.json"
    variant_path = directory / "verified-variant-manifest.json"

    manifest = json.loads(path.read_text(encoding="utf-8"))
    variant_manifest = json.loads(variant_path.read_text(encoding="utf-8"))

    original = next(
        artifact
        for artifact in manifest["artifacts"]
        if artifact["type"] == "org.example.annotations"
    )
    verified_variant = next(
        artifact
        for artifact in variant_manifest["artifacts"]
        if artifact["type"] == "org.example.annotations.variant"
    )

    baseline = deepcopy(original)
    baseline["id"] = "annotation-baseline"
    baseline["type"] = "org.example.annotations.baseline"

    variant = deepcopy(verified_variant)

    bindings = [
        {"value": "Synthetic baseline", "token": "baseline"},
        {"value": "Synthetic variant", "token": "variant"},
    ]

    # This script owns the preview roster. Repeated runs are idempotent.
    # Both verification manifests reside beside their referenced files.
    manifest["artifacts"] = [original, baseline, variant]
    manifest["dimensions"] = {"sample": bindings}

    path.write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
