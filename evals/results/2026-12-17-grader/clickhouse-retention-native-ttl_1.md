```bash
clickhouse-client -q "ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY DELETE"
# Before: dry-run SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY; backup ALTER TABLE logs.events FREEZE
# Native TTL, no cron. Purges existing rows via mutation (rewrites parts, heavy), then keeps purging on merges.
```