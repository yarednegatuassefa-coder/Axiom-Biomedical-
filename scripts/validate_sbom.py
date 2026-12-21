from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def validate_cyclonedx_sbom(path: Path) -> dict[str, Any]:
    path = path.expanduser().resolve(strict=True)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read CycloneDX SBOM JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise TypeError("CycloneDX SBOM root must be a JSON object.")
    components = payload.get("components")
    errors: list[str] = []
    if payload.get("bomFormat") != "CycloneDX":
        errors.append("bomFormat must be CycloneDX.")
    if payload.get("specVersion") != "1.7":
        errors.append("specVersion must be 1.7.")
    if not isinstance(components, list) or not components:
        errors.append("SBOM must contain a non-empty components array.")
        components = []
    for index, component in enumerate(components):
        if not isinstance(component, dict):
            errors.append(f"Component {index} must be an object.")
            continue
        if not isinstance(component.get("name"), str) or not component["name"].strip():
            errors.append(f"Component {index} is missing a name.")
        if not isinstance(component.get("version"), str) or not component["version"].strip():
            errors.append(f"Component {index} is missing a version.")
    metadata = payload.get("metadata")
    root_component = metadata.get("component") if isinstance(metadata, dict) else None
    return {
        "schema_version": "1.0",
        "status": "valid" if not errors else "invalid",
        "bom_format": payload.get("bomFormat"),
        "spec_version": payload.get("specVersion"),
        "component_count": len(components),
        "root_component": root_component,
        "errors": errors,
        "source_file": path.name,
        "limitations": [
            "This checks basic CycloneDX structure and component identity fields; it does not verify package provenance, license correctness or vulnerability status.",
            "The SBOM describes the exact pinned Python requirements lock, not OS packages or external bioinformatics executables.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Axiom's CycloneDX JSON SBOM.")
    parser.add_argument("--file", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = validate_cyclonedx_sbom(args.file)
    rendered = json.dumps(report, indent=2, sort_keys=True)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    return 0 if report["status"] == "valid" else 2


if __name__ == "__main__":
    raise SystemExit(main())
