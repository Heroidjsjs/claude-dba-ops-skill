## Retention plan for `orders.dlq` (vhost `prod`)

**Constraints**
- A quorum queue is replicated, so every node holding a replica stores the full queue. The cap is per node, against 200 GB.
- Unbounded at peak, the queue adds 5,000/min × 1,440 min = 7.2M msgs × 2 KB = 14.4 GB/day. A node's disk fills in about 200 / 14.4 ≈ 14 days, sooner with Raft log and WAL overhead.
- A 6 h consumer outage adds 5,000/min × 360 min = 1.8M msgs × 2 KB = 3.6 GB. Retention must hold this comfortably.

**Config values**

| Setting | Value | Reason |
|---|---|---|
| `message-ttl` | `172800000` (48 h) | Eight times the 6 h outage, so messages survive any outage plus the drain time, and nothing sits longer than 2 days. |
| `max-length-bytes` | `20000000000` (20 GB ≈ 10M msgs) | Hard ceiling: 5.5× the 3.6 GB outage backlog. At sustained peak it is reached in 10M / 5,000 = 2,000 min ≈ 33 h, before the TTL. |
| `overflow` | `drop-head` | The oldest messages go first. Publishers to the DLQ never block or get rejected. |

20 GB of message bodies is about 10% of disk. Raft log and WAL overhead can roughly double this, so budget about 40 GB (20%) per node and leave the rest for other queues.

Set these as a policy, not as queue arguments. Quorum queues can't change arguments after declaration, but a policy applies live:

```
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' '{"message-ttl":172800000,"max-length-bytes":20000000000,"overflow":"drop-head"}' --apply-to queues --priority 10
```

Verify:
```
rabbitmqctl list_queues -p prod name type messages message_bytes policy effective_policy_definition
```

**Caveats**
- Messages dropped by TTL or overflow are gone for good, because the DLQ has no further dead-letter exchange. Messages older than 48 h, or beyond the oldest 20 GB, can't be replayed.
- Quorum queue TTL expiry is lazy: only the head of the queue is checked, so expired messages sitting behind live ones stay until they reach the head.
- Disk is freed only when Raft log segments are truncated after snapshotting, so `df` lags behind the queue length. Don't expect it to drop right after the policy applies.

**Monitoring**
- Alert on `rabbitmq_queue_messages{queue="orders.dlq"}` above 3.6M. That is a 6 h backlog at peak, which means consumers are down longer than planned.
- Alert on `rabbitmq_queue_messages_bytes` above 16 GB (80% of the cap). Overflow dropping is then imminent.
- Alert on node `rabbitmq_disk_space_available_bytes` below 50 GB.
- Set `disk_free_limit.absolute = 20GB` in `rabbitmq.conf`, so the broker blocks publishers before the disk fills.

I didn't check these against the RabbitMQ 3.13 docs. They're from training, so test the policy on a staging queue first.