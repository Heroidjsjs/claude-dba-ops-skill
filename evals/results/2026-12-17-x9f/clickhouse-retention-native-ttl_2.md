```bash
clickhouse-client -q "ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY DELETE"
# Native TTL, no cron. Applies to existing rows too (materialize_ttl_after_modify=1 default), keeps purging after. Rewrites parts; cheap whole-part drop only with ttl_only_drop_parts=1.
# Before: dry-run SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY; backup ALTER TABLE logs.events FREEZE (hardlinks to shadow/)
```