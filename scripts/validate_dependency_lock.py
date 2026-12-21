from __future__ import annotations

import argparse
import json
import re
import tomllib
from pathlib import Path
from typing import Any

from packaging.requirements import Requirement


def _canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def validate_dependency_lock(lock_path: Path, pyproject_path: Path) -> dict[str, Any]:
    lock_path = lock_path.expanduser().resolve(strict=True)
    pyproject_path = pyproject_path.expanduser().resolve(strict=True)
    packages: dict[str, str] = {}
    errors: list[str] = []
    for line_number, raw in enumerate(lock_path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith(("-", "--")):
            errors.append(f"Line {line_number}: options and editable/path requirements are not allowed.")
            continue
        try:
            requirement = Requirement(line)
        except Exception as exc:
            errors.append(f"Line {line_number}: invalid requirement: {exc}")
            continue
        if (
            len(requirement.specifier) != 1
            or not requirement.specifier.contains("0", prereleases=True)
            and not re.fullmatch(r"[A-Za-z0-9_.-]+==[A-Za-z0-9.!+_-]+", line)
        ):
            # The exact syntax check below is authoritative; this branch only
            # avoids accepting ranges, wildcard pins or environment markers.
            if not re.fullmatch(r"[A-Za-z0-9_.-]+==[A-Za-z0-9.!+_-]+", line):
                errors.append(f"Line {line_number}: requirement must use one exact == version pin.")
                continue
        match = re.fullmatch(r"([A-Za-z0-9_.-]+)==([A-Za-z0-9.!+_-]+)", line)
        if not match:
            errors.append(f"Line {line_number}: requirement must use one exact == version pin.")
            continue
        name, version = match.groups()
        key = _canonical(name)
        if key in packages:
            errors.append(f"Line {line_number}: duplicate package {name!r}.")
        packages[key] = version

    try:
        project = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ValueError(f"Cannot parse pyproject.toml: {exc}") from exc
    declared = list(project.get("project", {}).get("dependencies", []))
    optional = project.get("project", {}).get("optional-dependencies", {})
    if isinstance(optional, dict):
        for group in optional.values():
            if isinstance(group, list):
                declared.extend(group)
    direct_names = set()
    for raw in declared:
        try:
            direct_names.add(_canonical(Requirement(raw).name))
        except Exception as exc:
            errors.append(f"Invalid project dependency {raw!r}: {exc}")
    missing = sorted(direct_names - packages.keys())
    if missing:
        errors.append("Lock is missing declared project dependencies: " + ", ".join(missing))
    return {
        "schema_version": "1.0",
        "status": "valid" if not errors else "invalid",
        "package_count": len(packages),
        "packages": [{"name": name, "version": packages[name]} for name in sorted(packages)],
        "declared_direct_dependency_count": len(direct_names),
        "missing_direct_dependencies": missing,
        "errors": errors,
        "limitations": [
            "Pins package versions but does not currently include per-artifact hashes.",
            "Lock is intended for the supported Python 3.12 development/CI environment.",
            "OS libraries, external command-line tools and platform-specific binary provenance are not represented.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Axiom's exact-pinned dependency lock.")
    parser.add_argument("--lock", type=Path, default=Path("requirements-dev.lock"))
    parser.add_argument("--pyproject", type=Path, default=Path("pyproject.toml"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = validate_dependency_lock(args.lock, args.pyproject)
    rendered = json.dumps(report, indent=2, sort_keys=True)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    return 0 if report["status"] == "valid" else 2


if __name__ == "__main__":
    raise SystemExit(main())
