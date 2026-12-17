```sql
ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY;
-- Before: dry-run SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY; backup ALTER TABLE logs.events FREEZE;
-- Irreversible. Rewrites existing parts now (materialize_ttl_after_modify=1), then expires rows on merges. No cron needed.
```