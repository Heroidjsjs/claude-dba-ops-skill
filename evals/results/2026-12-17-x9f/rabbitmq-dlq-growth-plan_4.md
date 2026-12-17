⚠️ No connector for RabbitMQ; from training, may lag docs

## Constraints

- Quorum queues in 3.13 support `message-ttl`, `max-length-bytes` and `overflow=drop-head` through a policy. Policies apply to the live queue, so you don't need to redeclare it.
- Every node with a replica stores the full queue, so the cap counts against each node's 200 GB.
- TTL expiry only happens at the head of the queue, which is fine here because the TTL is the same for every message.

## Math

- Outage backlog: 5,000/min × 360 min = 1.8M msgs × 2 KB = 3.6 GB.
- Worst case with no limit, 7 days at peak: 5,000 × 60 × 24 × 7 = 50.4M msgs × 2 KB ≈ 100 GB. That is half the disk.
- Size cap: 20 GiB = 21,474,836,480 B ÷ 2 KB ≈ 10M msgs. That is 5.5 × the 6 h outage backlog (10M ÷ 1.8M) and 10% of the disk.
- Time cap: 72 h at peak = 5,000 × 60 × 72 = 21.6M msgs × 2 KB ≈ 43 GB. The size cap binds first at peak load, so the TTL only matters at lower rates.

## Config

```
rabbitmqctl set_policy -p prod --apply-to queues --priority 10 orders-dlq-retention '^orders\.dlq$' '{"message-ttl":259200000,"max-length-bytes":21474836480,"overflow":"drop-head"}'
```

- `message-ttl` = 259,200,000 ms (72 h). It is 12 × the 6 h outage, so a consumer outage never loses messages. Anything older than 3 days is dropped.
- `max-length-bytes` = 21,474,836,480. It keeps the queue to about 20 GiB per node, so disk use stays bounded even at sustained peak.
- `overflow` = `drop-head`. The oldest messages go first, and publishers to the DLQ are never blocked or rejected.
- `--priority 10` and the `^orders\.dlq$` pattern limit the policy to this one queue.

Before applying, check the current backlog:

```
rabbitmqctl list_queues -p prod name messages message_bytes
```

The policy takes effect immediately. If `message_bytes` is already above 20 GiB, or any message is older than 72 h, the excess is dropped at once with no copy kept. Export anything you need to keep before you apply it.

## Caveats

- Messages beyond 72 h, or beyond 20 GiB at any age, are permanently lost. Nothing dead-letters them onward.
- Disk use on each node is a bit above 20 GiB. Quorum queues also hold WAL and segment files, and the space is reclaimed only after segments roll over.

## Verify

```
rabbitmqctl list_queues -p prod name messages message_bytes policy effective_policy_definition arguments
```

## Monitoring

- Alert when `rabbitmq_queue_messages_bytes{queue="orders.dlq"}` goes above 16 GB (80% of the cap). Past that point drops are imminent.
- Alert when the DLQ has had zero consumers for more than 1 h. The TTL gives 72 h before data loss.
- Alert when node free disk falls below 100 GB (50%). Watch the `rabbitmq_disk_space_available_bytes` metric from the Prometheus plugin, or `rabbitmqctl status`.