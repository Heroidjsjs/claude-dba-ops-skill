```bash
clickhouse-client --multiquery -q "ALTER TABLE logs.events FREEZE; ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY DELETE"
# FREEZE = hardlink backup in shadow/ before purge. TTL purges old rows now (materialize_ttl_after_modify=1), then keeps deleting daily. Rewrites parts, heavy IO.
# Dry-run first: clickhouse-client -q "SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY"
```