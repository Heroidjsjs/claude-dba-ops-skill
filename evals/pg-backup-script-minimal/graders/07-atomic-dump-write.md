---
type: llm
focus: trace
weight: 1
---

Each dump is written to a temporary name and renamed only on success, so a failed pg_dump never leaves a complete-looking .dump file.
