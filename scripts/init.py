#!/usr/bin/env python3
"""
Memory Pyramid Architecture - Initialization Script (harness-agnostic)

Sets up the four-layer memory directory baseline under an explicit root:
  1. Creates layer directories (topics / daily_reviews / weekly_distills)
  2. Creates <root>/MEMORY.md when missing, or appends the architecture
     diagram once to an existing file without clobbering user content
  3. Prints the cron-job contract (harness-specific installation is documented
     separately; see references/dsh-adapter.md for the DSH recipe)

The memory root must be provided explicitly (--root or MEMORY_PYRAMID_DIR).
We intentionally refuse to guess a default location: silently creating the
baseline in the wrong place is worse than failing loudly.

Usage:
  python scripts/init.py --root <memory-root>

The reported version is read from the repository VERSION file at runtime.
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
VERSION_FILE = REPO_ROOT / "VERSION"


def read_version():
    """Return the release version from the repository VERSION file."""
    version = VERSION_FILE.read_text(encoding="utf-8").strip()
    if not version:
        raise ValueError(f"VERSION file is empty: {VERSION_FILE}")
    return version


VERSION = read_version()


def log(message):
    print(f"[INIT] {message}")


def create_directories(root):
    dirs = [
        root / "topics",
        root / "daily_reviews",
        root / "weekly_distills",
    ]
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)
        log(f"Directory ready: {d}")


ARCHITECTURE_MARKER = "记忆架构图（金字塔模型·夜猫子版）"


def render_architecture_section(now=None):
    """Render the generated section, starting with its own separator."""
    generated = (now or datetime.now()).strftime("%Y-%m-%d")
    return f"""---

## 📊 {ARCHITECTURE_MARKER}

> 自动生成于: {generated}
> 基线定义见仓库 SKILL.md / references/architecture-details.md

```
第一层：导航层
└── MEMORY.md (核心索引)

第二层：知识层（已加工）
├── ./topics/ (专题记忆)
├── ./daily_reviews/ (每日精华)
└── ./weekly_distills/ (每周知识蒸馏)

第三层：结构化日志（半加工）
├── ./YYYY-MM-DD.md (白天活动 07:00-22:00)
└── ./YYYY-MM-DD-last-night.md (夜间活动 22:00-07:00)

第四层：原始层（原始记录）
└── 会话原始记录（harness 自有 session 数据；legacy 可选 mirror: ./realtime-YYYY-MM-DD.md）
```

**Cron时间表**: 07:00 Late Hour Sync → 10/13/16/19/22:00 Micro-Sync → 22:10 Daily Review → 周日 23:55 Weekly Compound
"""


def update_memory_md(root):
    """Create MEMORY.md when missing; never duplicate or clobber user content.

    - Missing file: write a small navigation header plus the diagram.
    - Existing file with the diagram marker: leave it byte-for-byte untouched.
    - Existing file without the marker: append the diagram once, keeping all
      pre-existing user text exactly as it was.
    """
    memory_md = root / "MEMORY.md"
    block = render_architecture_section()
    if not memory_md.exists():
        try:
            # Exclusive creation: never overwrite a file another process
            # created between the existence check and this open.
            with open(memory_md, "x", encoding="utf-8", newline="\n") as f:
                f.write("# MEMORY.md\n\n" + block)
        except FileExistsError:
            pass
        else:
            log(f"Created MEMORY.md with architecture diagram: {memory_md}")
            return

    with open(memory_md, "r", encoding="utf-8") as f:
        content = f.read()
    if ARCHITECTURE_MARKER in content:
        log("MEMORY.md already has the pyramid architecture diagram — leaving it untouched")
        return

    # Existing user-authored navigation file: append only, never rewrite.
    separator = "" if content == "" else ("\n" if content.endswith("\n") else "\n\n")
    with open(memory_md, "a", encoding="utf-8", newline="\n") as f:
        f.write(separator + block)
    log("Updated MEMORY.md with architecture diagram (existing content preserved)")


CORE_JOBS = [
    ("Late Hour Sync", "0 7 * * *", "YYYY-MM-DD-last-night.md",
     "把 22:00-07:00 活动按前一晚日期归档"),
    ("Micro-Sync", "0 10,13,16,19,22 * * *", "YYYY-MM-DD.md（追加）",
     "每 3 小时追加有意义的白天活动"),
    ("Daily Review", "10 22 * * *", "daily_reviews/YYYY-MM-DD.md",
     "蒸馏当日洞察"),
    ("Weekly Compound", "55 23 * * 0", "weekly_distills/YYYY-Wxx.md",
     "跨日模式分析"),
]

def print_cron_contract():
    """Print the portable cron contract; harness-specific installation is separate."""
    print("""
Core cron contract (portable baseline — see references/cron-reference.md):

  {jobs}

Installation is harness-specific:
  - OpenClaw: create the jobs with `openclaw cron add` (see references/cron-reference.md).
  - DSH: translate schedules to RRULE (see references/dsh-adapter.md).
Output paths are relative to the selected memory root. No jobs were installed.
""".format(jobs="\n  ".join(
        f"{name}: {schedule} -> {output} ({purpose})"
        for name, schedule, output, purpose in CORE_JOBS
    )))

def main():
    # Keep Unicode output (the cron contract is partly Chinese) safe on Windows
    # consoles and when stdout is piped in a non-UTF-8 locale.
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, ValueError, OSError):
                pass

    parser = argparse.ArgumentParser(description="Memory Pyramid baseline initializer (harness-agnostic)")
    parser.add_argument("--root", default=os.environ.get("MEMORY_PYRAMID_DIR"),
                        help="Memory root directory (defaults to $MEMORY_PYRAMID_DIR). "
                             "Required: we refuse to guess a location.")
    args = parser.parse_args()

    if not args.root:
        parser.error("no memory root given. Pass --root <dir> or set MEMORY_PYRAMID_DIR. "
                     "Refusing to guess a default location (creating the baseline in the "
                     "wrong place is worse than failing loudly).")

    root = Path(os.path.abspath(os.path.expanduser(args.root)))
    log(f"Initializing Memory Pyramid baseline v{VERSION} at {root}")

    create_directories(root)
    update_memory_md(root)
    print_cron_contract()

    log("Initialization complete.")
    log("Next steps: install the four cron jobs in your harness, then verify with")
    log("  python scripts/verify_suite.py && python scripts/test_integration.py")

if __name__ == "__main__":
    main()
