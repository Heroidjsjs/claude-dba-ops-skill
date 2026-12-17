```bash
clickhouse-client -q "ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY"
# Native TTL: purge now + auto forever. Existing rows expire via background merges, not instant. Irreversible: first dry-run `SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY`, backup `ALTER TABLE logs.events FREEZE`.
# Force now: `OPTIMIZE TABLE logs.events FINAL` (heavy, rewrites parts). Verify: `SHOW CREATE TABLE logs.events`.
```