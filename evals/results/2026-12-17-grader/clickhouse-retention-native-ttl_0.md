```sql
ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY DELETE;
-- Native TTL beats scheduled DELETE. Applies to existing rows too (materialize_ttl_after_modify=1 default). Purge async via merges, not instant.
-- Before: dry-run `SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY;` then backup `ALTER TABLE logs.events FREEZE;`
```