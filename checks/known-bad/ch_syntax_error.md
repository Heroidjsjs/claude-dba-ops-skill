```sql
ALTER TABLE logs.events MODIFY TTL ts + INTERVL 90 DAY;
```
