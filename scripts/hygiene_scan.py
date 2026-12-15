#!/usr/bin/env python3
"""Repository hygiene checks for Memory Pyramid Architecture.

Keep checks deterministic and dependency-free so they work in CI and local clones.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_SCRIPTS = {"bootstrap", "verify", "smoke", "hygiene", "sync:drift"}
SECRET_PATTERNS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)authorization:\s*bearer\s+[A-Za-z0-9._~+/=-]{16,}"),
    re.compile(r'''(?i)\b(api[_-]?key|secret|password|token)['"]?\s*[:=]\s*['"]?[^'"\s,}]{12,}'''),
    re.compile(r'(?i)(?:[a-z]:[\\/]+users[\\/]+|/(?:home|Users)/)[a-z0-9_.-]+'),
    re.compile(r'(?i)\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b'),
    re.compile(r'\b(?:gh[pousr]_|github_pat_|sk-)[\w-]{20,}'),
]
TEXT_SUFFIXES = {
    "", ".md", ".py", ".json", ".jsonl", ".yml", ".yaml", ".toml", ".txt", ".sh",
}


def git_files() -> list[Path]:
    if not (ROOT / '.git').exists():
        # Exported source archives have no index. Never scan an enclosing repository.
        return [p for p in ROOT.rglob('*') if p.is_file() and '__pycache__' not in p.parts]
    out = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
    return [ROOT / name for name in out.decode('utf-8').split('\0') if name]


def fail(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)


def main() -> int:
    package_path = ROOT / "package.json"
    if not package_path.exists():
        fail("package.json is missing")
    package = json.loads(package_path.read_text(encoding="utf-8"))
    scripts = set((package.get("scripts") or {}).keys())
    missing = sorted(REQUIRED_SCRIPTS - scripts)
    if missing:
        fail(f"package.json missing scripts: {', '.join(missing)}")

    bad_artifacts: list[str] = []
    secret_hits: list[str] = []
    for path in git_files():
        rel = path.relative_to(ROOT).as_posix()
        if "__pycache__/" in rel or rel.startswith(".pytest_cache/") or rel.endswith(".pyc"):
            bad_artifacts.append(rel)
            continue
        if (path.is_symlink() or path.suffix not in TEXT_SUFFIXES
                or path.name.startswith('.env') or path.name == 'MEMORY.md'
                or (path.suffix == '.jsonl' and rel != 'examples/recall.jsonl')):
            bad_artifacts.append(rel)
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            bad_artifacts.append(rel)
            continue
        for pattern in SECRET_PATTERNS:
            if pattern.search(text):
                secret_hits.append(rel)
                break

    if bad_artifacts:
        fail("tracked generated artifacts found: " + ", ".join(sorted(bad_artifacts)))
    if secret_hits:
        fail("possible secret material found in: " + ", ".join(sorted(set(secret_hits))))

    print("hygiene_scan: ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
