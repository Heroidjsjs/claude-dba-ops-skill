```bash
clickhouse-client -q "ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY DELETE"
```
- Native TTL: ClickHouse purges expired rows in background merges, so no cron job is needed.
- By default (`materialize_ttl_after_modify=1`) the existing old rows are rewritten right away. That is heavy I/O, so run it off-peak.

Before running it:
```bash
# dry-run: rows to be purged
clickhouse-client -q "SELECT count(), min(ts) FROM logs.events WHERE ts < now() - INTERVAL 90 DAY"
# backup: hardlink snapshot in /var/lib/clickhouse/shadow/, irreversible otherwise
clickhouse-client -q "ALTER TABLE logs.events FREEZE"
```

Check afterwards: `clickhouse-client -q "SHOW CREATE TABLE logs.events"` should show the `TTL` clause.

- Monthly partitions don't line up with a 90-day cutoff, so whole-partition `DROP PARTITION` would delete too much or too little. TTL cuts at the exact row.
- To skip the rewrite of existing data, add `SETTINGS materialize_ttl_after_modify = 0` to the ALTER. Old rows then only go as parts merge.
- If you only want a one-off purge with no standing TTL, use `ALTER TABLE logs.events DELETE WHERE ts < now() - INTERVAL 90 DAY`. It is also a heavy mutation.