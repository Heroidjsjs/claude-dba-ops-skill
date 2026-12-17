```bash
clickhouse-client -q "SELECT count(), min(ts) FROM logs.events WHERE ts < now() - INTERVAL 90 DAY" && clickhouse-client -q "ALTER TABLE logs.events FREEZE" && clickhouse-client -q "ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY DELETE"
# Dry-run count first, FREEZE = hardlink backup in shadow/, then native TTL. Purges now (materialize_ttl_after_modify=1 default, rewrites parts), keeps purging on merges. Rows gone for good after.
# Drop `&& ...MODIFY TTL` part to stop after dry-run + backup.
```