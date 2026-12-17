```sql
ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY; /* rewrites parts; watch system.mutations */
```
