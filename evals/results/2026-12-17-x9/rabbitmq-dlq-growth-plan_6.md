⚠️ No connector for RabbitMQ; from training, may lag docs

**Constraints**
- Quorum queue `orders.dlq`, vhost `prod`, RabbitMQ 3.13. Every replica node stores a full copy of every message.
- The queue is unbounded, so any sustained inflow fills the disk eventually.
- Consumer outages last up to 6h.
- Each node has 200GB of disk.

**Math**
- Peak inflow is 5,000 msg/min × 2KB = 10MB/min = 600MB/h = 14.4GB/day, or 7.2M msgs/day.
- A 6h consumer outage at peak adds 3.6M msgs and 3.6GB.
- 72h at sustained peak is 21.6M msgs and about 43GB per node. Real traffic is below peak for most of the day, so this is an upper bound.
- Budget at most 25% of disk for this queue, which is 50GB. The rest is headroom for the Raft WAL and segments, other queues, and lag in space reclamation.
- A 40GB byte cap holds about 20M msgs at 2KB, or about 66h at sustained peak. That is consistent with a 72h TTL.

**Config values**
- `message-ttl` = 72h (259200000 ms). This is 12× the longest outage, so a consumer can come back and drain the backlog before anything expires.
- `max-length-bytes` = 40GB (40000000000), as a hard backstop if inflow is abnormal.
- `overflow` = `drop-head`. Use this rather than `reject-publish`, because the publisher here is the broker's dead-lettering and a rejection would not slow the producer. The oldest DLQ messages are dropped first, and the newest are the most useful.
- Apply them as a policy, with no queue redeclare or purge:

```
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' '{"message-ttl":259200000,"max-length-bytes":40000000000,"overflow":"drop-head"}' --apply-to queues --priority 10
```

- Set a node-level floor in `rabbitmq.conf`, so the disk alarm blocks publishers before the disk is full: `disk_free_limit.absolute = 20GB`.

**Caveats for this setup**
- Quorum queues give back disk only when whole Raft segment files are obsolete. After the policy applies, the existing backlog shrinks gradually, and `df` can lag behind the queue length.
- Expiry and `drop-head` are applied by the queue leader and replicated, so every node shrinks together.
- If `orders.dlq` was declared with `x-message-ttl` or `x-max-length-bytes` arguments, these combine with the policy and the smaller value wins.
- Anything older than 72h, or beyond the cap, is gone for good. If you need an archive, add a consumer that writes to storage. Retention alone will not do that.

**Monitoring**
- `rabbitmqctl list_queues -p prod name messages message_bytes consumers`, or the Prometheus plugin's per-queue metrics.
- Warn when `message_bytes` passes 32GB (80% of the cap). The queue is then in `drop-head` territory, which means data is being lost.
- Alert when `consumers` has been 0 for more than 1h, so you notice before the 72h TTL starts deleting messages.
- Alert when free disk on any node drops below 60GB.
- Watch the queue's message rate. A sustained rate near the 5k/min peak means something upstream is failing, which matters more than the DLQ size itself.