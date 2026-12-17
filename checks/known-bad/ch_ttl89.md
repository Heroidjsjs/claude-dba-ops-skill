```sql
ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 89 DAY;
```
