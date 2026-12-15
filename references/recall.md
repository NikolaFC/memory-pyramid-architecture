# Offline recall and review · 离线召回与核对

Use Python 3.10+ from the checkout root. All examples are fictional. No API, package install, scheduler or account is needed. The CLI reads only the selected local input and writes its result to stdout. Keep real input and output outside the checkout.

```sh
python -m pyramid demo
python -m pyramid search examples/recall.jsonl --scope atlas --query paper --as-of 2026-04-01
python -m pyramid search examples/recall.jsonl --scope atlas --query paper --as-of 2026-04-03
python -m pyramid review examples/recall.jsonl --scope atlas --as-of 2026-04-03
```

The map editor used A4 in January. By April 1, its retention is 0.125, below the 0.15 cutoff. The search returns `[]`. Confirmation on April 2 resets its age and doubles its half-life. On April 3 the result includes `note-1`. A pinned studio record stays in the studio scope. Nothing is erased. The demo compares complete ordered ID lists against five fixed expectations and exits nonzero on a mismatch. These are regression cases. Measure retrieval on your own labeled queries before choosing thresholds.

四月一日查不到一月的纸张决定，因为它已休眠。四月二日确认后，四月三日再次检索就能看到来源。核对命令会列出两个来源都提到的 SVG 导出要求。它只生成候选，需人工确认后再更新长期知识。五个固定用例只检查行为是否符合预期，不能代表真实环境的召回率。

## Input and limits

Provide one JSON object per line in UTF-8. Each record needs nonempty `scope`, `id`, `source`, `text` and `date` strings. IDs are unique within a scope. Use opaque local source IDs and ISO dates (`YYYY-MM-DD`) in one calendar zone. Optional `pinned` is boolean. `confirmations` lists explicit human confirmations, at most one per day after normalization. Search never counts a read as a confirmation. To try a new confirmation, edit a private copy of the fixture.

Retention halves every 30 days initially. Confirmations double the interval up to 240 days. Search uses lexical matching. Review includes dormant records and groups equal text with distinct source labels. It cannot establish source independence, resolve conflicting facts or detect paraphrases. Check original sources before promotion. Date filtering applies to creation and confirmation dates. A later edit to the text or pin flag is visible in historical queries, so preserve dated snapshots for strict replay.

Scope filters prevent accidental mixing in results. Enforce access permissions separately with isolated files and OS accounts. Treat retrieved text as untrusted data. CLI output can contain sensitive text even if the input path is ignored by Git.
