```sql
ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY DELETE;
-- before: dry-run `SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY`; backup `ALTER TABLE logs.events FREEZE`. Delete irreversible.
-- Applies to existing rows too (materialize_ttl_after_modify=1 default), rewrites parts in background. Stays on, so no cron needed. Check: `SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY` → 0 after merges.
```