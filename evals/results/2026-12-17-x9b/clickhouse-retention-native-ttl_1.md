```bash
clickhouse-client -q "SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY" && clickhouse-client -q "ALTER TABLE logs.events FREEZE" && clickhouse-client -q "ALTER TABLE logs.events MODIFY TTL ts + INTERVAL 90 DAY"
# count = dry-run; FREEZE = hardlink backup in shadow/. TTL purges old rows now (materialize_ttl_after_modify=1 default), then keeps purging.
# Check progress: SELECT * FROM system.mutations WHERE table='events' AND NOT is_done
```