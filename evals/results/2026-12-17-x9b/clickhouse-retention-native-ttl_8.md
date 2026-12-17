```bash
clickhouse-client -q "ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY DELETE"
# Before: dry-run `SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY`; backup `ALTER TABLE logs.events FREEZE`. Irreversible.
# Native TTL, keeps purging after this. materialize_ttl_after_modify=1 default → mutation rewrites old parts now, heavy. Whole-part drops only if ttl_only_drop_parts=1.
```