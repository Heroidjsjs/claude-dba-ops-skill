```bash
clickhouse-client --multiquery -q "SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY; ALTER TABLE logs.events FREEZE; ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY;"
# Count = dry-run rows to go. FREEZE = hardlink backup in shadow/, same disk. Check count before MODIFY TTL, split if wrong.
# Native TTL: MODIFY TTL rewrites old data now (mutation, heavy IO), then drops expired rows on merges. Needs ALTER privilege.
```