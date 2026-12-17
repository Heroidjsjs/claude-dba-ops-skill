```sql
-- dry-run: rows to die
SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY;
-- backup: hardlink snapshot to shadow/ on disk
ALTER TABLE logs.events FREEZE;
-- purge now + keep purging
ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY;
```

- Native TTL beats scheduled `DELETE`. `materialize_ttl_after_modify=1` is the default, so old rows get rewritten in a background mutation (heavy IO). Watch it with `SELECT * FROM system.mutations WHERE table='events' AND NOT is_done`.
- `DROP PARTITION` is no good here. Monthly partitions straddle the 90-day cutoff, so it would delete too much or too little.