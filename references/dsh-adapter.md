# DSH Adapter — Memory Pyramid on DeepSeek Harness

This document maps the portable Memory Pyramid baseline onto **DeepSeek
Harness (DSH)** deployments. It contains no deployment-specific paths or
identifiers; substitute your own `<memory-root>`.

## Mapping overview

| Baseline concept | OpenClaw deployment | DSH deployment |
|---|---|---|
| Four layer directories | under the OpenClaw workspace | under your `<memory-root>` (e.g. a shared memory dir) |
| Layer 4 raw sources | OpenClaw session transcripts / memory index | DSH session records (`session.jsonl` / `.zstd` per session) |
| Retrieval index (QMD collections) | `qmd` CLI + `openclaw.json` | DSH retrieval skill/tools over plain files (read/glob/grep) |
| Scheduler | `openclaw cron add` | any durable scheduler; current DSH also exposes `schedule_create` |
| Model selection | deployment-specific | deployment-specific; not fixed by the pyramid |

## Initializing the baseline

```bash
python3 scripts/init.py --root ../demo-memory
```

`init.py` creates layer directories and a navigation file, appends the diagram
once if missing, and prints the scheduling contract. Choose the data directory
with `--root` or `MEMORY_PYRAMID_DIR`. Keep it outside the source checkout.

## Scheduling the four core jobs

The jobs can run on any durable scheduler. Model selection is a deployment
choice, not a scheduling requirement.

| Job | Fictional UTC schedule | Output (relative to `<memory-root>`) |
|---|---|---|
| Late Hour Sync | daily 07:00 | `YYYY-MM-DD-last-night.md` (previous night's date) |
| Micro-Sync | daily 10:00, 13:00, 16:00, 19:00, 22:00 | append to `YYYY-MM-DD.md` |
| Daily Review | daily 22:10 | `daily_reviews/YYYY-MM-DD.md` |
| Weekly Compound | Sunday 23:55 | `weekly_distills/YYYY-Wxx.md` (or dated file) |

Legacy deployments may express these as five-field cron entries, respectively
`0 7 * * *`, `0 10,13,16,19,22 * * *`, `10 22 * * *`, and `55 23 * * 0`.
Do not confuse that legacy syntax with current DSH `schedule_create`, which
takes one `DTSTART` line and one RFC 5545 `RRULE` line. Equivalent fictional
examples, with no model selection implied:

```text
Late Hour Sync
DTSTART;TZID=Etc/UTC:20300101T070000
RRULE:FREQ=DAILY;BYHOUR=7;BYMINUTE=0

Micro-Sync
DTSTART;TZID=Etc/UTC:20300101T100000
RRULE:FREQ=DAILY;BYHOUR=10,13,16,19,22;BYMINUTE=0

Daily Review
DTSTART;TZID=Etc/UTC:20300101T221000
RRULE:FREQ=DAILY;BYHOUR=22;BYMINUTE=10

Weekly Compound
DTSTART;TZID=Etc/UTC:20300106T235500
RRULE:FREQ=WEEKLY;BYDAY=SU;BYHOUR=23;BYMINUTE=55
```

Use an explicit IANA timezone in `DTSTART;TZID=...`; never assume the host's
local timezone. A timezone-aware rule preserves local clock time across
daylight-saving changes. These examples intentionally use UTC.

### Inputs per job

- **Late Hour Sync / Micro-Sync** need *recent session activity* as input.
  Point their context at DSH session records covering the window since the
  previous successful run, plus the current structured log. Late Hour Sync
  should additionally receive the previous day's log; it attributes 22:00-07:00
  activity to the previous night (see night-owl rules in
  `references/architecture-details.md`).
- **Daily Review** needs the current day log, the previous-night log (may be
  missing — treat honestly), and the navigation-layer files (index / todos /
  active tasks).
- **Weekly Compound** needs the most recent 7 `daily_reviews/*.md`.

Outputs: Late Hour Sync, Daily Review, and Weekly Compound write full files;
Micro-Sync **appends** a timestamped section to the day log.

### Scheduler and worker requirements

The scheduler triggers work; the worker supplies these capabilities:

1. **Session extraction** — read compressed DSH session records and extract
   user/assistant text messages since a given timestamp (skip system-injected
   context snapshots; they are noise for memory distillation).
2. **Glob context** — inject the N most recently modified files matching a
   pattern (for Weekly Compound's review inputs).
3. **Append output mode** — Micro-Sync must append, never overwrite.
4. **Cross-day and calendar correctness** — Late Hour Sync names its output
   with the *previous* night's date. Compute windows and dates in the
   configured timezone, including midnight, month/year boundaries, and DST
   transitions; do not subtract "24 hours" from a formatted local date.
5. **Idempotency and deduplication** — key a run by job, logical window, and
   source watermark. Retries must not duplicate Micro-Sync sections or
   reprocess the same source records. Full-file outputs should be replaced
   atomically from the same logical input window.
6. **Missed-run reconciliation** — persist the last successful watermark and
   schedule. After downtime, process the unprocessed window (or explicitly
   bounded backfill), rather than silently starting at "now" or inventing
   activity. Keep a visible backlog/failure state.
7. **Multi-device isolation** — use device-qualified source cursors, run keys,
   locks, and output staging. Do not share a mutable cursor between devices;
   merge only complete, source-attributed artifacts and resolve write
   conflicts explicitly.
8. **Source traceability** — retain source record IDs/paths, timestamps,
   device ID, and content hashes or watermarks with each derived artifact.
   Keep private source references out of public summaries.

If the worker cannot extract session activity, sync jobs must report "no
source data" instead of fabricating activity.

## Retrieval on DSH

QMD collections have no DSH equivalent; use the harness's plain-file tools
and follow the baseline retrieval priority
(see `scripts/config.json` → `retrieval_priority`):

1. `daily_reviews/` — distilled daily insights
2. `weekly_distills/` — cross-day patterns
3. `topics/` — long-term thematic truth
4. `YYYY-MM-DD.md` — structured day log
5. `YYYY-MM-DD-last-night.md` — structured night log
6. raw session records — exact recall only

Index coverage is not recall. Report indexed sources, bytes/records, freshest
source timestamp, and indexing failures separately from retrieval evaluation.
A green index-health check only proves known sources were processed; it does
not prove a query returns the right memory. Measure recall separately with a
small fictional labeled query set and known expected sources.

Track at least per-job last success, lag from scheduled time, processed versus
expected source count, backlog age, retry/dedup count, and write failures.
These are health signals, not proof of semantic quality.

## Validation checklist

After installation, verify:

- [ ] All four jobs exist with the expected schedules and timezone.
- [ ] The scheduler syntax and timezone are explicit; LLM model policy is
      documented separately when applicable.
- [ ] Micro-Sync appends distinct logical runs; replaying one run adds nothing.
- [ ] Late Hour Sync names its output with the previous night's date.
- [ ] A duplicate trigger does not duplicate output or advance the watermark.
- [ ] A simulated missed run backfills only the unprocessed source window.
- [ ] Two fictional devices cannot overwrite each other's cursors or outputs.
- [ ] Derived artifacts retain source and device attribution.
- [ ] Index coverage and retrieval recall are reported as separate checks.
- [ ] Jobs with no source data report that honestly instead of fabricating.
- [ ] Retrieval reads the distilled layers before the raw layer.

## Night-owl boundary

22:00-07:00 activity belongs to the previous night (configurable in
`scripts/config.json` → `night_owl`). Keep job schedules, file naming, and
prompt instructions consistent with this boundary when you customize it.
