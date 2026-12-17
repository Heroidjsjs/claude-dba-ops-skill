```bash
clickhouse-client --multiquery -q "ALTER TABLE logs.events FREEZE; ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY DELETE"
# Dry-run first: SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY. FREEZE = hardlink backup in shadow/, keep until verified.
# TTL stays permanent, old rows purged by background merge. Undo: ALTER TABLE logs.events REMOVE TTL.
```