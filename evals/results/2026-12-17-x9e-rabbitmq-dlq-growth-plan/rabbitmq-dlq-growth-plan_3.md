⚠️ No connector for RabbitMQ; from training, may lag docs

**Constraints**
- Quorum queues keep a full copy on every member, so each node holds the whole backlog. Size against one node's 200 GB.
- Unbounded at peak: 5,000/min × 1,440 min = 7.2M msgs/day × 2 KB = 14.4 GB/day per node. 200 GB / 14.4 GB/day ≈ 13.9 days until disk fills.
- The 6h consumer outage is small: 5,000/min × 360 min = 1.8M msgs × 2 KB = 3.6 GB. It's not the sizing driver. Retention is.
- Quorum queues in 3.13 support `message-ttl`, `max-length`, `max-length-bytes` and `overflow` (`drop-head` or `reject-publish`) through policy.

**Math**
- Disk budget for this queue: about 25% of 200 GB = 50 GB. The rest is headroom for Raft WAL and segment overhead, other queues, and the OS.
- TTL of 3 days = 4,320 min × 5,000 = 21.6M msgs × 2 KB = 43.2 GB at sustained peak. Real traffic averages below peak, so actual usage will be lower.
- Byte cap: 50 GB = 50,000,000,000 bytes. It sits just above the 43.2 GB TTL ceiling, so TTL normally trims first and the cap only fires on a longer-than-peak burst.

**Config**
```bash
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":259200000,"max-length-bytes":50000000000,"overflow":"drop-head"}' \
  --apply-to queues --priority 10
```
- `message-ttl` = 259,200,000 ms (3 days). Messages stay available for 12 back-to-back 6h consumer outages, then expire. This is the main retention rule.
- `max-length-bytes` = 50,000,000,000. This is the hard disk guard if inflow exceeds the peak assumption. It counts body bytes only, so real disk use runs higher. That is why the budget is 25% of the disk and not more.
- `overflow` = `drop-head`. When the cap is hit, the oldest messages go first and publishers never block. `orders.dlq` is a DLQ, so blocking publishers would stall the upstream `orders` flow.
- `^orders\.dlq$` is anchored so no other queue on `prod` matches.
- Optional broker-wide guard in `rabbitmq.conf`: `disk_free_limit.absolute = 20GB`. The default of 50 MB raises the disk alarm only once nodes are almost full, and that alarm blocks all publishers on the node. At 20 GB there is about 1.4 days of unbounded growth at peak left to react.

**Caveats**
- Messages dropped by TTL or `drop-head` are permanently lost. Nothing is dead-lettered from the DLQ unless a DLX is configured.
- If the queue already holds more than 50 GB when the policy is applied, the oldest messages are trimmed immediately. Check `message_bytes` first (command below) if that backlog matters.
- Disk is reclaimed only when Raft segment files are fully truncated, so `df` lags behind the queue's message count after expiry.

**Verify**
```bash
rabbitmqctl list_policies -p prod
rabbitmqctl list_queues -p prod name type messages message_bytes policy arguments
```
`type` must show `quorum`, `policy` must show `orders-dlq-retention`, and `arguments` should show no x-args that you didn't expect.

**Monitoring**
- Alert at `message_bytes` > 40 GB (80% of the cap). This means a sustained overload, since the TTL ceiling is 43.2 GB. Also alert on `messages` growth with zero consumers.
- Alert on free disk per node below 100 GB (half the disk). Prometheus plugin metrics: `rabbitmq_queue_messages`, `rabbitmq_disk_space_available_bytes`.
- Alert on any `drop-head` activity, meaning `message_bytes` pinned near 50 GB. It means the DLQ is overflowing and the consumer or upstream failures need attention.