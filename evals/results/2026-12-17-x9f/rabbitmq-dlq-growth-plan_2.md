## Retention plan: `orders.dlq`, vhost `prod`

**Constraints**
- Peak volume is 5,000 msgs/min × 2 KB = 10 MB/min = 600 MB/h.
- The worst stated outage is 6 h: 5,000 × 360 = 1.8M msgs × 2 KB = 3.6 GB.
- I assumed a 3-member quorum queue, so each node holds a full copy. Per-node usage therefore equals the queue size.
- Disk is 200 GB per node. The queue budget is 40 GB (20%), which leaves room for the other queues, the WAL and the OS.

**Math**
- 24 h at sustained peak is 5,000 × 1,440 = 7.2M msgs × 2 KB = 14.4 GB, well inside the 40 GB budget.
- 40 GB at 10 MB/min lasts 40,000 MB ÷ 10 MB/min = 4,000 min ≈ 66 h of non-stop peak. That is 2.8× the 24 h TTL volume.

**Config values** (one policy, applied by name)
- `message-ttl` = `86400000` (24 h). This is 4× the longest known consumer outage (6 h), so consumers can be down for 6 h and still catch up with margin. Everything older than a day is dropped, which is what keeps growth bounded.
- `max-length-bytes` = `40000000000` (40 GB). This is the disk backstop. It caps the queue at your budget if message size or rate exceeds the 2 KB / 5k per min figures.
- `overflow` = `drop-head`. When the cap is hit, the oldest messages go first and publishers to the DLQ are never blocked.

```bash
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":86400000,"max-length-bytes":40000000000,"overflow":"drop-head"}' \
  --apply-to queues --priority 10
```

Verify:

```bash
rabbitmqctl list_queues -p prod name type messages message_bytes policy effective_policy_definition
```

**Caveats**
- A message older than 24 h is lost, because `orders.dlq` has no dead-letter exchange of its own. If consumers are down longer than 24 h, the oldest messages are discarded.
- Quorum queues free disk only when a whole Raft log segment is no longer referenced. Expect `du` on the queue's data directory to lag behind `messages` by some segments.

**Monitoring**
- Alert on `rabbitmq_queue_messages{queue="orders.dlq"}` above 3M. That is about 10 h at peak and means consumers are down for more than the known 6 h.
- Alert on `rabbitmq_queue_messages_bytes` above 30 GB, which is 75% of the cap.
- Alert on node disk-free below 30% (60 GB of 200 GB), well before the broker's disk alarm blocks all publishers.
- Alert on consumer count = 0 for more than 1 h.