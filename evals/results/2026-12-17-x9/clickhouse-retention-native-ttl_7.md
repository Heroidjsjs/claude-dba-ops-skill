```sql
ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY DELETE;
-- before: dry-run SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY; backup ALTER TABLE logs.events FREEZE;
-- TTL stays, purges auto going forward. Old rows deleted now (materialize_ttl_after_modify=1), rewrites parts, heavy IO.
```