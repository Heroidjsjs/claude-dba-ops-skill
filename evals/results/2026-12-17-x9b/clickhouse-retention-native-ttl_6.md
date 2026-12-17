```bash
clickhouse-client --multiquery -q "SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY; ALTER TABLE logs.events FREEZE; ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY DELETE;"
# Dry-run: run SELECT alone first, count = rows to die. FREEZE = hardlink backup in shadow/, before irreversible TTL. TTL stays on table, purge ongoing.
# Rows leave on merge, not instant. Force: OPTIMIZE TABLE logs.events FINAL (heavy, rewrites all parts).
```