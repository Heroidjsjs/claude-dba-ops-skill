**Constraints**
- Assumption: a 3-member quorum queue, with one full replica per node. Each node stores the whole queue, so sizing is per node.
- RabbitMQ 3.13 quorum queues support `message-ttl`, `max-length-bytes` and `overflow=drop-head`. A policy applies them without redeclaring the queue.
- Messages dropped by TTL or `drop-head` are deleted for good. The DLQ has no further dead-letter target.

**Math (per node)**
- Consumer outage: 5,000/min × 360 min = 1.8M msgs × 2 KB = 3.6 GB.
- 24 h at sustained peak: 5,000/min × 1,440 min = 7.2M msgs × 2 KB = 14.4 GB.
- 7 days at sustained peak: 5,000/min × 10,080 min = 50.4M msgs × 2 KB = 100.8 GB, which is 50% of the disk. That is too much.
- I assume on-disk size is about 2× payload for metadata and Raft log/WAL. So the 14.4 GB worst case is about 29 GB on disk, roughly 15% of 200 GB.

**Config**
```
rabbitmqctl set_policy -p prod orders-dlq-retention "^orders\.dlq$" \
  '{"message-ttl":86400000,"max-length-bytes":20000000000,"overflow":"drop-head"}' \
  --apply-to queues
```
- `message-ttl` = 86,400,000 ms (24 h). This is 4× the 6 h consumer outage, so messages survive any outage seen so far. It also caps the worst case at 14.4 GB.
- `max-length-bytes` = 20,000,000,000 (20 GB). It is a hard backstop above the 14.4 GB TTL worst case. At about 2× overhead it holds disk use to about 40 GB (20% of 200 GB), which leaves room for the other queues, the WAL and the disk alarm.
- `overflow` = `drop-head`. The oldest messages go first and publishers to the DLQ are never blocked.

**Caveats**
- Applying the policy to the existing backlog drops everything older than 24 h, and anything beyond 20 GB, immediately and permanently.
- Quorum queues free disk only when Raft log segments are truncated. Expect used disk to fall lazily, not the moment messages expire.

**Verify**
```
rabbitmqctl list_policies -p prod
rabbitmqctl list_queues -p prod name type messages message_bytes consumers policy arguments
```

**Monitoring**
- Alert on `orders.dlq` `message_bytes` above 15 GB. At that point the 24 h TTL is no longer the binding limit, and `drop-head` is about to delete messages younger than 24 h.
- Alert on `consumers` = 0 for more than 4 h. That is two-thirds of the longest outage so far, and well inside the 24 h TTL.
- Alert on node disk free below 30% (`rabbitmq_disk_space_available_bytes` from the Prometheus plugin). Also check that `disk_free_limit` is set.