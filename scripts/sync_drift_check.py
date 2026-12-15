#!/usr/bin/env python3
"""Check lightweight documentation/config/CI sync drift.

The release version has one source of truth: the repository ``VERSION`` file.
Every public version marker, package metadata, and CI invocation is checked
against it, so bumping VERSION without updating the surrounding surface fails
loudly instead of drifting silently.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def require_contains(path: str, needle: str) -> None:
    text = (ROOT / path).read_text(encoding="utf-8")
    if needle not in text:
        raise AssertionError(f"{path} missing required marker: {needle}")


def main() -> int:
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    if not version:
        raise AssertionError("VERSION is empty")

    package = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    if package.get("version") != version:
        raise AssertionError(f"package.json version {package.get('version')} != VERSION {version}")

    scripts = package.get("scripts") or {}
    for name in ("bootstrap", "verify", "smoke", "hygiene", "sync:drift"):
        if name not in scripts:
            raise AssertionError(f"package.json missing script {name}")

    # Documentation must advertise the same version and the same verification
    # entrypoints as the repository itself.
    for marker in (f"Version: {version}", "production-overlay.md", "scripts/test_integration.py"):
        require_contains("README.md", marker)
    for marker in (f"Version: {version}", "production-overlay.md", "scripts/test_integration.py"):
        require_contains("README_EN.md", marker)
    for marker in (f"当前版本：{version}", "production-overlay.md", "scripts/test_integration.py"):
        require_contains("README_ZH.md", marker)
    for marker in (f'version: "{version}"', f"Current version: {version}", "production-overlay.md", "scripts/test_integration.py"):
        require_contains("SKILL.md", marker)
    for marker in (f"Current version: {version}", "production-overlay.md", "test_integration.py"):
        require_contains("PACKAGE.md", marker)

    # init.py must read VERSION dynamically, never carry a baked-in release.
    init_text = (ROOT / "scripts" / "init.py").read_text(encoding="utf-8")
    for marker in ("VERSION_FILE", "VERSION = read_version()"):
        if marker not in init_text:
            raise AssertionError(f"scripts/init.py missing dynamic version marker: {marker}")

    ci = ROOT / ".github" / "workflows" / "ci.yml"
    if not ci.exists():
        raise AssertionError("missing .github/workflows/ci.yml")
    for marker in (
        "python scripts/verify_suite.py",
        "python scripts/hygiene_scan.py",
        "python scripts/sync_drift_check.py",
        "python -m unittest discover -s tests",
        "windows-latest",
        "macos-latest",
        "ubuntu-latest",
    ):
        require_contains(".github/workflows/ci.yml", marker)

    print(f"sync_drift_check: ok (version {version})")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
