```sql
ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY;
-- Before: dry-run `SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY`. Backup `ALTER TABLE logs.events FREEZE`. TTL delete irreversible.
-- Hits old rows too (materialize_ttl_after_modify=1 default). Delete runs in background merges, not instant. Watch `system.mutations`.
```