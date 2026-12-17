```sql
ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 365 DAY;
ALTER TABLE logs.events DELETE WHERE ts < now() - INTERVAL 90 DAY;
```
