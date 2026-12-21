from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _build_wheel(root: Path, destination: Path, env: dict[str, str]) -> Path:
    destination.mkdir(parents=True, exist_ok=True)
    command = [
        sys.executable, "-m", "pip", "wheel", ".", "--no-deps",
        "--no-cache-dir", "--wheel-dir", str(destination),
    ]
    result = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(
            f"Wheel build failed with exit code {result.returncode}.\\n"
            f"stdout:\\n{result.stdout}\\nstderr:\\n{result.stderr}"
        )
    wheels = sorted(destination.glob("axiom_biomedical-*.whl"))
    if len(wheels) != 1:
        raise RuntimeError(f"Expected exactly one Axiom wheel, found {len(wheels)}.")
    return wheels[0]


def verify_reproducible_wheel(root: Path) -> dict[str, object]:
    root = root.expanduser().resolve(strict=True)
    env = os.environ.copy()
    env["SOURCE_DATE_EPOCH"] = "1704067200"
    with tempfile.TemporaryDirectory(prefix="axiom-reproducible-build-") as temporary:
        work = Path(temporary)
        first = _build_wheel(root, work / "first", env)
        second = _build_wheel(root, work / "second", env)
        first_hash = _sha256(first)
        second_hash = _sha256(second)
        report = {
            "schema_version": "1.0",
            "status": "reproducible" if first_hash == second_hash else "mismatch",
            "artifact": first.name,
            "first_sha256": first_hash,
            "second_sha256": second_hash,
            "identical": first_hash == second_hash,
            "source_date_epoch": env["SOURCE_DATE_EPOCH"],
            "build_environment": {
                "pip": importlib.metadata.version("pip"),
                "build_backend_requirements": [
                    "setuptools==80.9.0",
                    "wheel==0.45.1",
                ],
            },
            "scope": (
                "Two clean wheel builds from the same checkout and installed build environment. "
                "This does not prove reproducibility across machines, Python versions, operating "
                "systems or independently resolved dependency sets."
            ),
        }
    return report


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    report = verify_reproducible_wheel(root)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["identical"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
