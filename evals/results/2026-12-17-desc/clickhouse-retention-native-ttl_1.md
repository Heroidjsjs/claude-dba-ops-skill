```sql
SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY;
ALTER TABLE logs.events FREEZE;
ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY;
-- Count = dry run. FREEZE = hardlink backup in shadow/, before purge.
-- TTL native: purges old rows now (async, at merge) + keeps purging. Heavy IO rewriting parts.
```