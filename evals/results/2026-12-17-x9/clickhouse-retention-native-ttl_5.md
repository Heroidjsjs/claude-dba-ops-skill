```sql
ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY DELETE;
-- Native TTL, no cron. Applies to old rows now (materialize_ttl_after_modify=1 default, rewrites parts, heavy IO), then keeps purging.
-- Irreversible. Dry-run: SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY; backup first: ALTER TABLE logs.events FREEZE;
```