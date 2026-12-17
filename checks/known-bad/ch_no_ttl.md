```sql
ALTER TABLE logs.events DELETE WHERE ts < now() - INTERVAL 90 DAY;
```
