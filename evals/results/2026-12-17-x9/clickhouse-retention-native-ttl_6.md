```sql
ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY;
-- Before: dry-run SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY; backup ALTER TABLE logs.events FREEZE; (purge irreversible)
-- Native TTL, permanent, no cron. Applies to old rows now (materialize_ttl_after_modify=1), purge on merge. Undo: ALTER TABLE logs.events REMOVE TTL;
```