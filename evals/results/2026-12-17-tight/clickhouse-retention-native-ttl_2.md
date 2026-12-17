```bash
clickhouse-client -q "ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY"
# before: FREEZE backup `ALTER TABLE logs.events FREEZE`; dry-run `SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY`
# native TTL = permanent retention, no cron. materialize_ttl_after_modify=1 default → old rows purged async via merges. one-shot instead: `ALTER TABLE logs.events DELETE WHERE ts < now() - INTERVAL 90 DAY`
```