#!/usr/bin/env python3
"""Core verification suite for Memory Pyramid Architecture.

Compiles every repository script, runs the standalone integration smoke test,
and runs the unittest suite under ``tests/`` using the current interpreter.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(cmd: list[str]) -> None:
    display = ["python", *cmd[1:]] if cmd and cmd[0] == sys.executable else cmd
    print("\n$", " ".join(display), flush=True)
    subprocess.run(cmd, cwd=str(ROOT), check=True)


def main() -> int:
    for script in sorted((ROOT / "scripts").glob("*.py")):
        run([sys.executable, "-m", "py_compile", str(script.relative_to(ROOT))])

    run([sys.executable, "-m", "unittest", "discover", "-s", "tests"])
    run([sys.executable, "scripts/test_integration.py"])
    print("\nverify_suite: ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
