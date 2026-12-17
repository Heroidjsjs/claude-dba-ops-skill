⚠️ No connector for RabbitMQ; from training, may lag docs

## Constraints
- Quorum queues keep a full copy of every message on each replica. Per-node disk use therefore equals queue size, not queue size ÷ nodes.
- A native policy handles this. A purge job isn't needed.
- No consumer-side TTL logic is needed. Expiry and length limits are enforced by the broker.

## Math
- Worst-case outage backlog: 5,000/min × 360 min = 1.8M msgs × 2 KB = 3.6 GB per node. That is 1.8% of 200 GB, so a 6h outage is not the risk.
- Unbounded growth is the risk. At peak, 5,000 × 1,440 min = 7.2M msgs/day × 2 KB = 14.4 GB/day per node. The disk is full in about 13 days of sustained peak.
- 72h retention: 5,000 × 4,320 min = 21.6M msgs × 2 KB = 43.2 GB per node, about 22% of disk.
- 50 GiB byte cap: 50 × 1,073,741,824 = 53,687,091,200 bytes, about 25M msgs at 2 KB, about 25% of disk.

## Config
Policy on vhost `prod`:

```
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":259200000,"max-length-bytes":53687091200,"overflow":"drop-head"}' \
  --apply-to queues
```

- `message-ttl` = 259,200,000 ms (72h). This is 12× the 6h consumer outage, so a long outage plus a slow drain still leaves time to replay. At peak it holds 43.2 GB per node.
- `max-length-bytes` = 53,687,091,200 (50 GiB). This is a hard backstop in case the rate exceeds the 5k/min peak. It leaves about 150 GB free for the WAL, segments, other queues and compaction.
- `overflow` = `drop-head`. When the cap is hit, the oldest messages go first. Dead-lettering never blocks.

Also set in `rabbitmq.conf` on every node:

```
disk_free_limit.absolute = 20GB
```

This blocks publishers at 20 GB free, well before the 200 GB disk fills.

## Caveats
- Applying the policy is irreversible. Messages older than 72h, and anything above 50 GiB, are dropped from the head. Check depth first and export anything you need to keep (see the first command under Verify).
- Expired messages are removed when they reach the queue head. Disk space returns only after the quorum queue rolls and truncates its segments, so `df` lags the policy by minutes to hours.
- Anything dropped by TTL or `drop-head` is lost permanently. `orders.dlq` has no further dead-letter target.

## Verify
```
rabbitmqctl list_queues -p prod name type messages message_bytes consumers policy effective_policy_definition arguments
rabbitmqctl list_policies -p prod
```

## Monitoring
- Alert when `orders.dlq` `message_bytes` exceeds 10 GB. That is above the 3.6 GB outage peak, so it means a sustained backlog.
- Alert when `consumers` = 0 for more than 15 min. The 6h outages will fire this. Page only after 2h.
- Alert when message count passes 20M. That is near the 72h ceiling, so the cap is close.
- Alert when node disk free drops below 80 GB. This is early warning before the 20 GB publisher block.
- Watch `rabbitmqctl list_alarms` and the `disk_free` metric on each node.