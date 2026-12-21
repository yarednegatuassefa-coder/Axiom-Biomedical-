from __future__ import annotations

from pathlib import Path

from axiom.dependency_lock import validate_dependency_lock


def test_dependency_lock_pins_all_declared_dependencies(tmp_path: Path) -> None:
    lock = tmp_path / "requirements.lock"
    project = tmp_path / "pyproject.toml"
    lock.write_text(
        "jsonschema==4.26.0\npytest==9.2.0\nruff==0.17.8\n"
        "setuptools==80.9.0\nwheel==0.45.1\n",
        encoding="utf-8",
    )
    project.write_text(
        '[build-system]\nrequires = ["setuptools==80.9.0", "wheel==0.45.1"]\n'
        '[project]\ndependencies = ["jsonschema>=4.22,<5"]\n'
        '[project.optional-dependencies]\ndev = ["pytest>=8", "ruff>=0.5"]\n',
        encoding="utf-8",
    )

    report = validate_dependency_lock(lock, project)

    assert report["status"] == "valid"
    assert report["package_count"] == 5
    assert report["missing_direct_dependencies"] == []


def test_dependency_lock_rejects_ranges_and_missing_direct_dependencies(tmp_path: Path) -> None:
    lock = tmp_path / "requirements.lock"
    project = tmp_path / "pyproject.toml"
    lock.write_text("jsonschema>=4.22,<5\n", encoding="utf-8")
    project.write_text('[project]\ndependencies = ["jsonschema>=4.22,<5"]\n', encoding="utf-8")

    report = validate_dependency_lock(lock, project)

    assert report["status"] == "invalid"
    assert any("exact == version pin" in error for error in report["errors"])
    assert report["package_count"] == 0


def test_dependency_lock_rejects_duplicate_normalized_package_names(tmp_path: Path) -> None:
    lock = tmp_path / "requirements.lock"
    project = tmp_path / "pyproject.toml"
    lock.write_text("my_package==1.0\nmy-package==1.0\n", encoding="utf-8")
    project.write_text("[project]\ndependencies = []\n", encoding="utf-8")

    report = validate_dependency_lock(lock, project)

    assert report["status"] == "invalid"
    assert any("duplicate package" in error for error in report["errors"])
