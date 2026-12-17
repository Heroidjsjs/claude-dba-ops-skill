```bash
clickhouse-client -q "SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY" && clickhouse-client -q "ALTER TABLE logs.events FREEZE" && clickhouse-client -q "ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY DELETE"
# count = dry run, rows to die. FREEZE = hardlink backup in shadow/ before irreversible delete.
# Native TTL, no cron DELETE. MODIFY TTL applies to old parts (materialize_ttl_after_modify=1 default), then merges keep purging.
```