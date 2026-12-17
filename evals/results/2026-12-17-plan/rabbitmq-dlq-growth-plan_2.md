⚠️ No connector for RabbitMQ; from training, may lag docs

**Constraints**
- Quorum queue on 3.13: a full replica on every node, so each node's 200GB holds a full copy.
- Quorum queues support `max-length`, `max-length-bytes` and per-queue `message-ttl` (policy). Per-message TTL is not supported on them in 3.13.
- A DLQ should drop its oldest messages (`drop-head`), not block publishers. `reject-publish` would push the failure back onto the producers of `orders`.

**Math** (peak, 2KB per message)

| Window | Messages | Bodies |
|---|---|---|
| 1 min | 5k | 10MB |
| 1h | 300k | 0.6GB |
| 6h outage | 1.8M | 3.6GB |
| 24h | 7.2M | 14.4GB |
| 72h | 21.6M | 43GB |
| 200GB disk at sustained peak | | about 14 days, with no headroom |

On-disk size is larger than body bytes because of Raft log, WAL and segment overhead. Plan for about 1.5× the body size.

**Config**
- Bytes cap: 40GB of bodies (42949672960). That is about 20M messages, about 60GB on disk, and 30% of the disk. It holds 11 times a 6h outage at peak.
- Time bound: 72h TTL (259200000 ms). This clears normal backlog even when the byte cap isn't reached.

```
rabbitmqctl set_policy -p prod --apply-to queues orders-dlq-retention '^orders\.dlq$' '{"message-ttl":259200000,"max-length-bytes":42949672960,"overflow":"drop-head"}' --priority 10
```

Check it with `rabbitmqctl list_policies -p prod` and `rabbitmq-diagnostics -q list_queues -p prod name messages message_bytes policy`.

Also set `disk_free_limit.absolute = 20GB` in `rabbitmq.conf`. The default is 50MB, which blocks publishers too late on a 200GB disk.

**Caveats for this setup**
- `max-length-bytes` counts body bytes only. Headers and Raft overhead are not counted, which is why the cap is 30% of the disk and not higher.
- Expired and dropped messages are removed at the head of the queue. Disk space is only freed when Raft segments are truncated after a snapshot, so `du` lags the message count.
- Dropped messages are lost silently. If you need them after 72h, archive them with a consumer before they expire.
- Policy changes apply to the live queue. Existing messages older than the TTL expire as they reach the head.

**Monitoring**
- Alert when `rabbitmq_queue_messages{queue="orders.dlq"}` is above 10M (50% of the cap), or `rabbitmq_queue_messages_bytes` is above 20GB.
- Alert when free disk on any node is below 40%.
- Page on any `disk_free_alarm`.
- Alert when consumer count on `orders.dlq` is 0 for more than 1h.