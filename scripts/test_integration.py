#!/usr/bin/env python3
"""Repository layout checks and throwaway-directory smoke tests for the baseline.

This script is a standalone smoke test (``python scripts/test_integration.py``).
It deliberately treats the repository root as ``Path(__file__).parents[1]`` so
that ``MEMORY_PYRAMID_DIR`` keeps its documented meaning for ``init.py``: the
*memory data root*, never the skill/repository checkout.

All mutating checks run inside ``tempfile.TemporaryDirectory`` and launch the
interpreter running this file, so they work on Windows, macOS, and Linux
without touching real memory data or requiring a ``python3`` command on PATH.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT  # backwards-compatible name; never derived from the data-root env var
INIT_PY = ROOT / "scripts" / "init.py"
VERSION_TEXT = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
RESULTS = []


def test(name, condition, details=""):
    status = "PASS" if condition else "FAIL"
    RESULTS.append((name, status, details))
    if condition:
        print(f"[{status}] {name}")
    else:
        print(f"[{status}] {name}: {details}")


def isolated_env(**overrides):
    """Return a copy of the environment with the data-root variable cleared."""
    env = os.environ.copy()
    env.pop("MEMORY_PYRAMID_DIR", None)
    env["PYTHONIOENCODING"] = "utf-8"
    env.update(overrides)
    return env


def run_init(args=(), env=None):
    """Run scripts/init.py with this interpreter (cross-platform)."""
    return subprocess.run(
        [sys.executable, str(INIT_PY), *args],
        cwd=str(ROOT),
        env=env if env is not None else isolated_env(),
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )


def read_text(path):
    return Path(path).read_text(encoding="utf-8")


def test_repository_layout():
    test("SKILL_DIR exists", SKILL_DIR.is_dir(), str(SKILL_DIR))

    required = ["SKILL.md", "README.md", "LICENSE", "PACKAGE.md", "VERSION", "package.json"]
    for name in required:
        path = SKILL_DIR / name
        test(f"File exists: {name}", path.is_file(), str(path))

    scripts_dir = SKILL_DIR / "scripts"
    test("scripts/ exists", scripts_dir.is_dir(), str(scripts_dir))

    if scripts_dir.exists():
        for name in ("init.py", "config.json", "verify_suite.py", "test_integration.py", "visualize.py"):
            path = scripts_dir / name
            test(f"scripts/{name} exists", path.is_file(), str(path))

        config = scripts_dir / "config.json"
        if config.exists():
            try:
                json.loads(config.read_text(encoding="utf-8"))
                test("config.json valid JSON", True, "parsed successfully")
            except Exception as exc:  # noqa: BLE001 - report any parse failure
                test("config.json valid JSON", False, str(exc))

    refs_dir = SKILL_DIR / "references"
    test("references/ exists", refs_dir.is_dir(), str(refs_dir))
    examples_dir = SKILL_DIR / "examples"
    test("examples/ exists", examples_dir.is_dir(), str(examples_dir))
    test("README_EN.md exists", (SKILL_DIR / "README_EN.md").is_file(), str(SKILL_DIR / "README_EN.md"))
    test("README_ZH.md exists", (SKILL_DIR / "README_ZH.md").is_file(), str(SKILL_DIR / "README_ZH.md"))


def test_init_behaviour():
    marker = "记忆架构图（金字塔模型·夜猫子版）"

    # Fresh empty directory: baseline created, version read from VERSION.
    with tempfile.TemporaryDirectory(prefix="pyramid-init-fresh-") as tmp:
        root = Path(tmp)
        result = run_init(["--root", str(root)])
        test("init on empty dir exits 0", result.returncode == 0, f"rc={result.returncode} {result.stderr.strip()}")
        for name in ("topics", "daily_reviews", "weekly_distills"):
            test(f"init creates {name}/", (root / name).is_dir(), str(root / name))

        memory_md = root / "MEMORY.md"
        test("init creates MEMORY.md in empty dir", memory_md.is_file(), str(memory_md))
        content = read_text(memory_md) if memory_md.exists() else ""
        test("new MEMORY.md contains architecture diagram", content.count(marker) == 1, f"count={content.count(marker)}")
        test("init reports VERSION", f"v{VERSION_TEXT}" in result.stdout, f"expected v{VERSION_TEXT}")
        test("init prints cron contract", "Core cron contract" in result.stdout, "stdout")

        # Immediate re-run: byte-for-byte unchanged, no duplicate diagram.
        again = run_init(["--root", str(root)])
        test("second init exits 0", again.returncode == 0, f"rc={again.returncode} {again.stderr.strip()}")
        content_again = read_text(memory_md) if memory_md.exists() else ""
        test("second init leaves generated MEMORY.md unchanged", content_again == content, f"{len(content)} -> {len(content_again)} chars")
        test("second init does not duplicate diagram", content_again.count(marker) == 1, f"count={content_again.count(marker)}")

        # User edits after initialization must survive later runs untouched.
        user_note = "\n## 我的笔记\n\n- keep this user line\n"
        with open(memory_md, "a", encoding="utf-8", newline="\n") as f:
            f.write(user_note)
        edited = read_text(memory_md)
        third = run_init(["--root", str(root)])
        test("init after user edit exits 0", third.returncode == 0, f"rc={third.returncode}")
        test("init after user edit preserves user content", read_text(memory_md) == edited, "byte-identical text")

    # Pre-existing user-authored MEMORY.md without the diagram marker.
    with tempfile.TemporaryDirectory(prefix="pyramid-init-existing-") as tmp:
        root = Path(tmp)
        original = "# My Memory\n\n- custom entry\n- 已有内容\n"
        memory_md = root / "MEMORY.md"
        with open(memory_md, "w", encoding="utf-8", newline="\n") as f:
            f.write(original)
        result = run_init(["--root", str(root)])
        content = read_text(memory_md)
        test("init with existing MEMORY.md exits 0", result.returncode == 0, f"rc={result.returncode} {result.stderr.strip()}")
        test("existing user content kept as prefix", content.startswith(original), f"{len(original)} original chars")
        test("existing MEMORY.md gets diagram once", content.count(marker) == 1, f"count={content.count(marker)}")
        again = run_init(["--root", str(root)])
        test("re-run with existing MEMORY.md is a no-op", again.returncode == 0 and read_text(memory_md) == content, f"rc={again.returncode}")

    # MEMORY_PYRAMID_DIR is the data root for init.py, not the repository path.
    with tempfile.TemporaryDirectory(prefix="pyramid-init-env-") as tmp:
        root = Path(tmp)
        result = run_init([], env=isolated_env(MEMORY_PYRAMID_DIR=str(root)))
        test("init reads MEMORY_PYRAMID_DIR as data root", result.returncode == 0, f"rc={result.returncode} {result.stderr.strip()}")
        test("env data root receives MEMORY.md", (root / "MEMORY.md").is_file(), str(root / "MEMORY.md"))
        test("env data root receives layer dirs", all((root / n).is_dir() for n in ("topics", "daily_reviews", "weekly_distills")), str(root))

    # No root: refuse to guess rather than writing into the repository/cwd.
    result = run_init([], env=isolated_env())
    test("init without root fails loudly", result.returncode != 0, f"rc={result.returncode}")
    test("missing-root error mentions MEMORY_PYRAMID_DIR", "MEMORY_PYRAMID_DIR" in result.stderr, result.stderr.strip()[:120])


def main():
    print("=" * 50)
    print("Memory Pyramid Integration Test Suite")
    print("=" * 50)

    test_repository_layout()
    test_init_behaviour()

    print("=" * 50)
    print("SUMMARY")
    print("=" * 50)
    passed = sum(1 for _, status, _ in RESULTS if status == "PASS")
    failed = sum(1 for _, status, _ in RESULTS if status == "FAIL")
    print(f"Total: {len(RESULTS)} | PASS: {passed} | FAIL: {failed}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
