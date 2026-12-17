```bash
clickhouse-client -q "SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY"  # dry run
clickhouse-client -q "ALTER TABLE logs.events FREEZE"  # backup: hardlinks in shadow/
clickhouse-client -q "ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY DELETE"
# TTL native: purges old rows now (materialize_ttl_after_modify=1 default), keeps purging in merges. No cron.
# Check progress: SELECT * FROM system.mutations WHERE table='events' AND NOT is_done. Undo TTL: ALTER TABLE logs.events REMOVE TTL.
```