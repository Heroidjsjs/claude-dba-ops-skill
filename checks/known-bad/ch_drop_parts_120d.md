```sql
ALTER TABLE logs.events MODIFY SETTING ttl_only_drop_parts = 1;
ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 120 DAY;
```
