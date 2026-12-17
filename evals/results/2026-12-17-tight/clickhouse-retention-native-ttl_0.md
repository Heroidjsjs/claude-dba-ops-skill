```bash
clickhouse-client -q "ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY DELETE"
# before: dry-run SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY; backup ALTER TABLE logs.events FREEZE
# TTL purges existing rows in background (materialize_ttl_after_modify=1) + keeps purging. one-off only: ALTER TABLE logs.events DELETE WHERE ts < now() - INTERVAL 90 DAY
```