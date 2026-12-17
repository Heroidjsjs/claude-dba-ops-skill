```sql
ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY;
-- Run first: dry-run `SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY;` and backup `ALTER TABLE logs.events FREEZE;`
-- Replaces any existing TTL (check `SHOW CREATE TABLE logs.events`). Old rows are deleted in background merges, not instantly, and the TTL then keeps purging going forward.
```