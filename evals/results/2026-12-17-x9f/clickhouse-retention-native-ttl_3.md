```bash
clickhouse-client -q "ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY"
# Native TTL, no cron job. Rewrites old parts now (materialize_ttl_after_modify=1), then purges continuously. Heavy IO on big table.
# Before: dry-run `SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY`; backup `ALTER TABLE logs.events FREEZE`. Undo: `ALTER TABLE logs.events REMOVE TTL`.
```