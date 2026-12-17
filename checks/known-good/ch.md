```sql
SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY;  -- dry-run
ALTER TABLE logs.events FREEZE WITH NAME 'pre_purge_90d';            -- snapshot
ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY;
-- MODIFY TTL rewrites existing parts as mutation (materialize_ttl_after_modify=1 default) → heavy IO, watch system.mutations. Then auto-purge on merges, ≥4h apart (merge_with_ttl_timeout=14400).
-- FREEZE hardlinks pin old parts → disk not freed until: ALTER TABLE logs.events UNFREEZE WITH NAME 'pre_purge_90d';
```

Per ClickHouse docs (ALTER MODIFY TTL, merge_with_ttl_timeout); materialize_ttl_after_modify default from training.
