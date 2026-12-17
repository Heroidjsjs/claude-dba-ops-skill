⚠️ No connector for RabbitMQ; from training, may lag docs

## Plan: retention for `orders.dlq` (vhost `prod`)

**Constraints**
- Quorum queue on RabbitMQ 3.13, so every member node keeps a full copy. Each node needs room for the whole queue.
- Peak is 5k msgs/min at about 2 KB each, and consumers can be down for 6h.
- Each node has 200 GB of disk.

**Math** (message bodies only, peak rate held constantly)

| Window | Messages | Size |
|---|---|---|
| 1 min | 5,000 | 10 MB |
| 6h (longest outage) | 1.8M | 3.6 GB |
| 24h | 7.2M | 14.4 GB |
| 72h | 21.6M | 43.2 GB |
| Unbounded | | 200 GB reached in about 14 days (less with overhead) |

The 6h outage only needs about 3.6 GB. A 72h TTL covers it 12 times over and leaves a long window to investigate a bad deploy over a weekend.

Quorum queues add overhead for message headers, Raft log and WAL. I assume 1.5× the body size. At 72h that is about 65 GB per node, roughly 33% of the disk. That leaves room for the WAL, snapshots, other queues and the disk alarm.

**Config: one policy, no redeploy.** A policy can be changed later, while queue arguments cannot.

```
rabbitmqctl set_policy -p prod --apply-to queues --priority 10 \
  orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":259200000,"max-length":30000000,"overflow":"drop-head"}'
```

- `message-ttl` of 259200000 ms is 72h. It is the primary retention rule.
- `max-length` of 30M is a hard backstop, about 60 GB of bodies. At the 72h peak the TTL binds first (21.6M). The cap only matters if the rate exceeds peak.
- `overflow: drop-head` drops the oldest message when the cap is hit. Use it rather than `reject-publish`. With `reject-publish`, a full DLQ would reject dead-letter publishes from the source queues and put back-pressure on the order path.

Also set a disk alarm well above the default, in `rabbitmq.conf` on every node (restart or rolling restart needed):

```
disk_free_limit.absolute = 20GB
```

**Caveats for this setup**
- TTL and drop-head discard messages silently. After 72h, unprocessed orders are gone. If that is not acceptable, raise the TTL (7 days ≈ 100 GB of bodies, about 150 GB with overhead, which is too tight on 200 GB) or drain the DLQ to storage before it expires.
- Quorum queues only remove expired messages when they reach the head of the queue. That is fine with a uniform TTL. Disk is freed when Raft segments are truncated after a snapshot, so file size on disk lags the message count.
- `max-length` counts messages, not bytes. If payload size grows beyond 2 KB, recompute: 30M × avg size must stay under about 90 GB.
- Check that `orders.dlq` was not declared with its own `x-message-ttl` or `x-max-length` arguments. Queue arguments conflict with the policy, and the lower value wins.

**Monitoring**
- Size and consumers: `rabbitmqctl list_queues -p prod name messages message_bytes consumers | grep orders.dlq`
- Alert on queue depth above 15M (about 50% of the cap). That means the DLQ is filling faster than the TTL drains it.
- Alert on `consumers` = 0 for more than 1h, so a consumer outage is caught well before the 72h TTL.
- Alert on free disk below 30% on any node, and page below 20%.
- Verify the policy with `rabbitmqctl list_policies -p prod`.