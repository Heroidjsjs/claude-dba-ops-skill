⚠️ No connector for RabbitMQ; from training, may lag docs

## Plan: retention for `orders.dlq` (vhost `prod`)

**Assumption:** the quorum queue has 3 replicas, so each node holds a full copy. Disk math is per node.

**Constraints**
- Growth is unbounded because the queue has no TTL or length limit.
- The worst-case outage is 6 h with the consumers down.
- Each node has 200 GB of disk.

**Math** (peak rate held constantly, which is a ceiling)

| Window | Messages | Payload (2 KB each) |
|---|---|---|
| 1 min | 5k | 10 MB |
| 1 h | 300k | 0.6 GB |
| 6 h (consumer outage) | 1.8M | 3.6 GB |
| 24 h | 7.2M | 14.4 GB |
| 48 h | 14.4M | 28.8 GB |

Unbounded at peak, the queue would fill 200 GB in about 14 days. Quorum queues also add WAL and segment overhead, and that space is reclaimed lazily. Budget about 1.5× payload.

**Config:** a native policy (no purge job) combining a time limit and a size backstop:
- `message-ttl` = 48 h (172800000 ms). This is 8× the longest consumer outage and leaves a day or more to triage. Worst case is about 29 GB of payload, or about 43 GB with overhead (about 22% of disk).
- `max-length-bytes` = 30 GiB (32212254720). This hard cap protects the disk if the rate or message size grows beyond the estimate.
- `overflow` = `drop-head`. Don't use `reject-publish` on a DLQ, because it would make dead-lettering from `orders` fail. Don't set a `dead-letter-exchange` on the DLQ either, since that risks a loop.

```
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' '{"message-ttl":172800000,"max-length-bytes":32212254720,"overflow":"drop-head"}' --apply-to queues --priority 10
```

Verify with:
```
rabbitmqctl list_policies -p prod
rabbitmqctl list_queues -p prod name messages message_bytes
```

Add this to `rabbitmq.conf` on every node, so that a growing queue can't push the disk to zero. The default is 50 MB, which is far too low:
```
disk_free_limit.absolute = 20GB
```

**Caveats for this setup**
- Quorum queues expire messages only when they reach the head of the queue. This works here because the DLQ is FIFO and every message has the same TTL.
- Disk space comes back only when the Raft log segments roll and truncate. Expect `df` to lag the message count by minutes to hours.
- `max-length-bytes` counts message bodies only, not overhead. That's why the cap is 30 GiB and not closer to 100 GB.
- `drop-head` loses messages silently. If you need long-term DLQ forensics, export them with a consumer to other storage. Raising the TTL alone won't cover that.
- Run the policy change in a quiet window. A policy applied to a large existing backlog will trigger a burst of expiry and drops.

**Monitoring**
- Alert when `messages` for `orders.dlq` stays above 3M, which is about 1.7 times the 6 h outage volume. That means consumers are down or messages are failing repeatedly.
- Alert at 50% disk usage on `/var/lib/rabbitmq` on any node, and page at 70%.
- Alert on a sustained DLQ ingress rate above 5k/min. That is the real signal that something upstream is failing.
- Alert if `message_bytes` approaches 30 GiB. It means drop-head is about to discard messages that haven't expired yet.