```sql
ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY DELETE;
-- native TTL, not manual DELETE. MODIFY TTL also applies to existing parts (materialize_ttl_after_modify=1 default), background merges drop rows. Irreversible, so first dry-run: SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY;
-- backup before: ALTER TABLE logs.events FREEZE; (hardlinks into shadow/). Later runs automatic.
```