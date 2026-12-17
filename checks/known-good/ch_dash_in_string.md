```sql
ALTER TABLE logs.events FREEZE WITH NAME 'pre--purge';
ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY;
```
