```sql
ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY DELETE;
-- Before: dry-run `SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY;` backup `ALTER TABLE logs.events FREEZE;`
-- Replaces existing TTL. Rewrites old parts now (materialize_ttl_after_modify=1), then purges auto.
```