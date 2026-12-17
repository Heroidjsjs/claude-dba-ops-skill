```bash
clickhouse-client -q "SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY"
clickhouse-client -q "ALTER TABLE logs.events FREEZE"
clickhouse-client -q "ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY"
# 1 dry-run count, 2 FREEZE backup (hardlinks in shadow/), 3 native TTL: purges now, keeps purging after.
# MODIFY TTL rewrites old parts (heavy IO), delete runs in background merges, not instant. Check: SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY → falls to 0.
```