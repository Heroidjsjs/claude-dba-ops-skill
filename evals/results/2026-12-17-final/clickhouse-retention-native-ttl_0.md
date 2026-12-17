```bash
clickhouse-client -n -q "ALTER TABLE logs.events FREEZE; ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY DELETE;"
# FREEZE = hardlink backup in shadow/. Dry-run: SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY
# Native TTL: rewrites old parts now (materialize_ttl_after_modify=1), then purges 90d rolling on merge. Heavy mutation on big table.
```