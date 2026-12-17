```sql
ALTER TABLE logs.events MODIFY TTL toDate(ts) + INTERVAL 90 DAY;
```
