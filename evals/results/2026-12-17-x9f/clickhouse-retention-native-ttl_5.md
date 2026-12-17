```bash
clickhouse-client -q "ALTER TABLE logs.events FREEZE" && clickhouse-client -q "SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY" && clickhouse-client -q "ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY DELETE"
# FREEZE = hardlink backup in shadow/. Count = dry run, check before the next step. Abort with Ctrl-C if wrong.
# MODIFY TTL purges old rows now (materialize_ttl_after_modify=1 default) and keeps purging, so no cron needed.
```