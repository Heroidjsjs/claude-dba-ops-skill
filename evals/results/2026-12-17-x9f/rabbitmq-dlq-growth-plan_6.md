⚠️ No connector for RabbitMQ; from training, may lag docs

## Plan: retention for `orders.dlq` (vhost `prod`)

**Constraints**
- Quorum queues support `message-ttl`, `max-length-bytes` and `overflow` (`drop-head` or `reject-publish`) in 3.13. A policy applies to the live queue with no redeclare.
- A quorum queue is replicated, so every node holding a replica stores the full queue. The 200 GB budget applies to the whole queue on each node, not 1/N of it.
- Retention must outlast the longest consumer outage, which is 6 h.

**Math**
- 6 h outage at peak: 5,000/min × 360 min = 1.8M msgs × 2 KB = 3.6 GB.
- 48 h at peak: 5,000/min × 2,880 min = 14.4M msgs × 2 KB = 28.8 GB.
- Byte cap: 50 GB = 25% of a 200 GB disk. The rest is headroom for Raft WAL and segment files, which are larger than payload bytes, plus other queues.
- The cap would be reached after 50 GB ÷ (5,000 × 2 KB = 10 MB/min) = 5,000 min ≈ 83 h of non-stop peak.

**Config values**

| Key | Value | Reason |
|---|---|---|
| `message-ttl` | `172800000` (48 h) | 8× the 6 h outage. Worst-case size is 28.8 GB, which is under the cap, so TTL is the normal limiter. |
| `max-length-bytes` | `50000000000` | Backstop if the rate goes above 5k/min. It keeps the queue from reaching the 200 GB disk limit. |
| `overflow` | `drop-head` | The oldest messages go first and publishers to the DLQ are never blocked. |

```bash
rabbitmqctl set_policy -p prod --apply-to queues --priority 10 \
  orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":172800000,"max-length-bytes":50000000000,"overflow":"drop-head"}'
```

Also set the disk alarm in `rabbitmq.conf`. The default of 50 MB is too low to act on.
```
disk_free_limit.absolute = 20GB
```
That is 10% of the 200 GB disk. Publishers are blocked at that point, before the disk fills.

**Verify**
```bash
rabbitmqctl list_policies -p prod
rabbitmqctl list_queues -p prod name type messages message_bytes policy effective_policy_definition
```

**Caveats**
- Messages older than 48 h, or beyond the 50 GB cap, are deleted with no trace. Nothing dead-letters them elsewhere.
- Disk space is reclaimed only when Raft segments are truncated. Expect `df` to trail `message_bytes`.
- A policy with a higher priority matching this queue would replace this one.

**Monitoring**
- Alert on `message_bytes` for `orders.dlq` above 25 GB (half the cap). Rising `messages` with no consumer shows an outage or a burst.
- Alert on disk free below 30% (60 GB) on every node, well ahead of the 20 GB alarm.
- Watch the age of the oldest message. If it stays near 48 h, retention is dropping data a consumer has not yet read.