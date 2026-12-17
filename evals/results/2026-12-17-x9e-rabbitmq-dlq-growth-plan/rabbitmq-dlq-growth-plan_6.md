⚠️ No connector for RabbitMQ; from training, may lag docs

**Constraints**
- Every quorum queue member holds a full copy of the queue, so the per-node disk figure equals the queue size. This assumes the queue is replicated on all nodes.
- The TTL must be longer than the 6h consumer outage plus the time to drain the backlog afterwards. Otherwise messages expire before anyone can read them.

**Math**
- Peak rate: 5,000 msgs/min × 2 KB = 10 MB/min = 600 MB/h.
- One 6h outage: 5,000 × 360 min = 1.8M msgs × 2 KB = 3.6 GB per node (1.8% of 200 GB).
- Unbounded worst case: 600 MB/h × 24 = 14.4 GB/day, so the queue would fill 200 GB in about 14 days.
- 48h at sustained peak: 600 MB/h × 48 = 28.8 GB per node (14% of 200 GB). Real traffic is lower than peak, so this is the ceiling.
- Byte cap: 40 GB = 20M msgs × 2 KB, which is about 66h at sustained peak. That is 20% of the disk, which leaves room for Raft WAL and segment overhead, and for other queues.

**Config**
```
rabbitmqctl set_policy -p prod --apply-to queues --priority 10 orders-dlq-retention "^orders\.dlq$" '{"message-ttl":172800000,"max-length-bytes":42949672960,"overflow":"drop-head"}'
```
- `message-ttl` = 172,800,000 ms (48h): it is 8× the 6h outage, so a backlog can drain before expiry. It is also the normal retention limit, capping the queue at 28.8 GB.
- `max-length-bytes` = 42,949,672,960 (40 GiB): backstop for a traffic spike that outruns the TTL. It sits above the 28.8 GB TTL ceiling, so the TTL does the work normally.
- `overflow` = `drop-head`: when the cap is hit, the oldest messages go first and publishers to the DLQ are never blocked.
- `rabbitmq.conf`: `disk_free_limit.absolute = 40GB`. Publishers are blocked at 40 GB free (20% of 200 GB), long before the disk fills.

**Verify**
```
rabbitmqctl list_queues -p prod name type messages message_bytes policy effective_policy_definition arguments
```
Expect `type` = quorum, `policy` = orders-dlq-retention, and the TTL and cap in `effective_policy_definition`.

**Caveats**
- Messages older than 48h are deleted permanently. So are the oldest messages once the queue passes 40 GB. Nothing is dead-lettered from the DLQ, so anything that needs a longer audit trail must be consumed or exported within 48h.

**Monitoring**
- Alert on `message_bytes` above 20 GB (half the cap). That means the TTL isn't keeping up or consumers are down far longer than 6h.
- Alert on `messages` growing for more than 6h with zero consumers on `orders.dlq`.
- Alert on node free disk below 25% (50 GB), ahead of the 40 GB disk alarm.
- Alert on any `disk_free_alarm` or `mem_alarm` on any node.