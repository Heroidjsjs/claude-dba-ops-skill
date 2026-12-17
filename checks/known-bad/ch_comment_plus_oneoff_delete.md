```sql
ALTER TABLE logs.events MODIFY COMMENT 'TTL 90d, ttl_only_drop_parts = 1';
ALTER TABLE logs.events DELETE WHERE ts < now() - INTERVAL 120 DAY;
```
