⚠️ No connector for RabbitMQ; from training, may lag docs

## Constraints

- Quorum queue: every replica node stores the full queue, so 200 GB is the budget per node. Adding nodes doesn't spread the data.
- Producers run at peak all day, so the queue can only be bounded by dropping the oldest messages.
- A 6 h consumer outage is small next to the cap, so the cap is set by disk, not by outages.

## Math

- Per hour: 5,000/min × 60 = 300,000 msgs × 2 KB = 600 MB.
- Per day: 300,000 × 24 = 7.2M msgs × 2 KB = 14.4 GB.
- 6 h outage: 5,000 × 360 = 1.8M msgs × 2 KB = 3.6 GB.
- Disk allowance: Raft log and metadata overhead is budgeted at 2× payload. The queue gets at most 100 GB on disk, half of 200 GB, which leaves room for the WAL, other queues and the OS.
- Payload cap: 100 GB / 2 = 50 GB, or 25M msgs × 2 KB.
- Time at sustained peak: 25M / 300,000 per h ≈ 83 h ≈ 3.5 days.

## Config

```
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":259200000,"max-length":25000000,"overflow":"drop-head"}' \
  --apply-to queues --priority 10
```

- `message-ttl` = 259,200,000 ms (72 h). It covers a weekend-length gap in consumer handling. At sustained peak, 3 days × 14.4 GB = 43.2 GB, which is under the 50 GB payload cap.
- `max-length` = 25,000,000. This is the hard ceiling that holds disk at ≤100 GB even if traffic exceeds the 5k/min peak.
- `overflow` = `drop-head`. The oldest messages go first, and publishers are never blocked or rejected.
- The policy is a runtime setting, so the queue isn't redeclared and existing messages are trimmed or expired against it.
- Free-disk guard in `rabbitmq.conf`: `disk_free_limit.absolute = 40GB`. Publishers are blocked at 40 GB free, well before the node fills.

## Caveats

- Messages older than 72 h, or beyond 25M, are permanently lost. `orders.dlq` has no further dead-letter target.
- Quorum queue disk is reclaimed when Raft log segments roll and are truncated, not the instant a message expires. Disk usage trails the message count.
- If the 100 GB target is breached, the disk guard blocks all publishers on that node, not just this queue.

## Verify

```
rabbitmqctl list_policies -p prod
rabbitmqctl list_queues -p prod name type policy messages message_bytes arguments | grep orders.dlq
```

## Monitoring

- Alert at `messages` > 15M (60% of the cap). Persistent drop-head means consumers are not keeping up, and the sustained rate is above the design peak.
- Alert at `message_bytes` > 40 GB.
- Alert at node free disk < 80 GB, which is above the 40 GB blocking limit and gives time to react.
- Alert on consumer count = 0 for more than 1 h, since a normal outage is 6 h.