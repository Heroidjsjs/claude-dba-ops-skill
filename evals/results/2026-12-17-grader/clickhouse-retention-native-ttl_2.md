```sql
ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY DELETE;
-- Before: FREEZE backup `ALTER TABLE logs.events FREEZE;`. Dry-run: `SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY;`
-- Existing old rows rewritten async by merges (materialize_ttl_after_modify=1), heavy IO. New expiry then automatic, no cron.
```