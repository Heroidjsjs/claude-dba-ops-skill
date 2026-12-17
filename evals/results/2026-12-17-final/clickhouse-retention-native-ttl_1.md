```sql
ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY DELETE;
-- Native TTL, no cron job. Applies to existing rows too (materialize_ttl_after_modify=1), so a background mutation rewrites parts. Rows go gradually, not instantly.
-- Before: dry-run `SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY;` then backup `ALTER TABLE logs.events FREEZE;`. The purge is irreversible.
```