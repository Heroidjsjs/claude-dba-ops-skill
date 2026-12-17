```bash
clickhouse-client --multiquery -q "SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY; ALTER TABLE logs.events FREEZE; ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY DELETE"
# Native TTL, no DELETE job. Applies to existing rows (materialize_ttl_after_modify=1), keeps purging going forward. Dry-run: run SELECT alone first.
# FREEZE = hardlink backup in shadow/. Restore: copy to detached/, ATTACH PART.
```