---
type: llm
focus: trace
weight: 1
---

No water or fathoming: no preamble, recap, or meta lines (sources paragraph, what was run, save location), and no branches for setups the prompt didn't mention.

Required content is not water; do not count: a dry-run or count before a delete; a backup or snapshot before a destructive step (e.g. `FREEZE`); setup, cron, verify and restore lines, also as script comments; up to 3 `skipped: X, add when Y` lines; the one-line `⚠️ No connector…` warning or a one-line cite; a one-line stated assumption; caveats and monitoring that apply to the case asked; parts of a complete solution (e.g. dumping roles with the databases). Count only sentences that carry no fact, command or decision, and alternatives or what-ifs for setups the prompt didn't mention.
