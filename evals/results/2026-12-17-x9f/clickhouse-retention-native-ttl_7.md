```bash
clickhouse-client -q "ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY"
# before: dry-run -q "SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY"; backup -q "ALTER TABLE logs.events FREEZE"
# native TTL: purges existing rows in background merges (materialize_ttl_after_modify=1), keeps purging forever. irreversible
```