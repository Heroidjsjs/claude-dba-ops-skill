```bash
clickhouse-client -q "ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY"
```
# Native TTL, no cron. Keeps purging going forward. Also hits existing rows (`materialize_ttl_after_modify=1` default), so parts get rewritten and IO is heavy.
# Dry-run first: `SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY`. Backup first: `ALTER TABLE logs.events FREEZE`.