```bash
clickhouse-client -q "ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY"
# TTL native: purge now (materialize_ttl_after_modify=1 default) + keep purging. Rewrites parts, heavy IO. Undo: ALTER TABLE logs.events REMOVE TTL.
# Before: dry-run SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY; backup ALTER TABLE logs.events FREEZE (hardlinks to shadow/).
```