```bash
clickhouse-client -q "SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY"
clickhouse-client -q "ALTER TABLE logs.events FREEZE"
clickhouse-client -q "ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY"
# 1 dry-run count, 2 FREEZE = hardlink backup in shadow/ (delete irreversible), 3 native TTL: purges old rows now + every merge after, no cron.
# Async, rewrites parts. Watch: SELECT * FROM system.mutations WHERE table='events' AND NOT is_done
```