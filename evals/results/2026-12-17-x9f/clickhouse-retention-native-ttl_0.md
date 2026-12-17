```bash
clickhouse-client --multiquery -q "ALTER TABLE logs.events FREEZE; ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY DELETE"
# Dry-run first: SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY. FREEZE = hardlink backup in shadow/, restore needs it.
# Native TTL = purge now (mutation rewrites old parts, heavy IO) and keeps purging forever. No cron needed.
```