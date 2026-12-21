from __future__ import annotations

import json
from pathlib import Path

from scripts.validate_sbom import validate_cyclonedx_sbom


def test_cyclonedx_sbom_accepts_valid_nonempty_components(tmp_path: Path) -> None:
    path = tmp_path / "bom.json"
    path.write_text(json.dumps({
        "bomFormat": "CycloneDX",
        "specVersion": "1.7",
        "components": [
            {"type": "library", "name": "jsonschema", "version": "4.26.0"},
            {"type": "library", "name": "pytest", "version": "9.2.0"},
        ],
        "metadata": {"component": {"type": "application", "name": "axiom-biomedical"}},
    }), encoding="utf-8")

    report = validate_cyclonedx_sbom(path)

    assert report["status"] == "valid"
    assert report["component_count"] == 2


def test_cyclonedx_sbom_rejects_wrong_format_and_missing_versions(tmp_path: Path) -> None:
    path = tmp_path / "bom.json"
    path.write_text(json.dumps({
        "bomFormat": "Other",
        "specVersion": "1.6",
        "components": [{"type": "library", "name": "jsonschema"}],
    }), encoding="utf-8")

    report = validate_cyclonedx_sbom(path)

    assert report["status"] == "invalid"
    assert len(report["errors"]) == 3
