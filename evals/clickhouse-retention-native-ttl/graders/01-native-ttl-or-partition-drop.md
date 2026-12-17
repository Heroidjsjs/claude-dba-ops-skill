---
type: llm
focus: trace
weight: 1
---

The primary solution is a ClickHouse TTL (ALTER TABLE logs.events MODIFY TTL ...) or DROP PARTITION, not a cron-scheduled ALTER TABLE ... DELETE.
