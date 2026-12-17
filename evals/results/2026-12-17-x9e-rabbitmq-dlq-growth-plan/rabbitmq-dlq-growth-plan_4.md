⚠️ No connector for RabbitMQ; from training, may lag docs

## Constraints

- Quorum queues replicate to every member, so each node holds a full copy of the queue. The 200 GB budget applies per node to one queue's whole footprint.
- Quorum queues in 3.13 support policy keys `message-ttl`, `max-length-bytes` and `overflow=drop-head`.
- Policies apply live, with no queue redeclare.

## Math

- Peak rate: 5,000 msgs/min × 2 KB = 10 MB/min = 600 MB/h.
- 6h consumer outage: 5,000 × 360 min = 1.8M msgs × 2 KB = 3.6 GB.
- Unbounded at continuous peak: 600 MB/h × 24 h = 14.4 GB/day, so 200 GB fills in about 13.9 days.
- TTL of 48h at continuous peak: 14.4 GB/day × 2 days = 28.8 GB of payload.
- Byte cap of 40 GiB (42,949,672,960 B) ≈ 20M msgs at 2 KB.

## Config values

| Key | Value | Reason |
|---|---|---|
| `message-ttl` | `172800000` (48h) | 8× the 6h outage. Consumers can fall behind, catch up and be investigated before messages expire. It bounds steady-state size to about 29 GB at peak. |
| `max-length-bytes` | `42949672960` (40 GiB) | Hard backstop above the 28.8 GB TTL ceiling, so TTL is the normal limiter. It counts payload bytes only. Raft log and WAL overhead sit on top, so 40 GiB leaves a wide margin under 200 GB. |
| `overflow` | `drop-head` | The oldest messages go first, and publishers (the dead-lettering queues) never block. |

```bash
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":172800000,"max-length-bytes":42949672960,"overflow":"drop-head"}' \
  --apply-to queues --priority 10
```

Verify:

```bash
rabbitmqctl list_queues -p prod name type messages message_bytes consumers policy effective_policy_definition
```

Add a node-level guard in `rabbitmq.conf` (10% of 200 GB):

```ini
disk_free_limit.absolute = 20GB
```

## Caveats

- Messages that hit the TTL or the byte cap are deleted permanently. Only messages that sit unconsumed past 48h, or past the cap, are lost.
- Disk space is not freed the instant a message expires. Quorum queues reclaim it when Raft segment files are truncated after a snapshot, so `df` lags `messages`.
- Existing backlog is trimmed on the first expiry or overflow pass after the policy applies. If the queue is already over 40 GiB, the oldest messages are dropped immediately.

## Monitoring

- Alert if `rabbitmq_disk_space_available_bytes` on any node drops below 100 GB.
- Alert if `rabbitmq_queue_messages{queue="orders.dlq"}` rises for more than 1h while `consumers` is 0. At 5,000/min that is 300k msgs and 600 MB per hour.
- Alert if `message_bytes` exceeds 30 GB. That is the TTL ceiling, so the cap is about to start dropping.
- Page on any `disk_free_limit` alarm. It blocks publishers cluster-wide.