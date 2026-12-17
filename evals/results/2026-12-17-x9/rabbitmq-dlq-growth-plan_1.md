⚠️ No connector for RabbitMQ; from training, may lag docs

## Plan: `orders.dlq` retention (vhost `prod`, quorum queue, 3.13)

**Constraints**
- The queue has no limits today, so it grows until the disk alarm blocks publishers on the whole node.
- Every replica holds the full queue, so each node's 200GB holds the whole backlog.
- Consumers can be down for 6h.
- DLQ messages arrive by dead-lettering from source queues. Don't use `overflow: reject-publish`, because a rejected dead-letter stalls the source queue. Use `drop-head`.

**Math (worst case, peak sustained 24/7)**

| Window | Messages | Payload |
|---|---|---|
| 1 min | 5,000 | 10 MB |
| 1 h | 300k | 0.6 GB |
| 6h outage | 1.8M | 3.6 GB |
| 24h | 7.2M | 14.4 GB |
| 72h | 21.6M | 43.2 GB |

- With no limits, the queue fills 200GB in about 14 days at peak. Real filling is slower, but the growth is unbounded.
- Assume about 1.5× on-disk overhead (Raft log segments plus WAL). That figure is my estimate, so confirm it with `df` against `message_bytes`.
- A 72h window therefore costs about 65GB per node.

**Retention choice**
- Keep messages 72h. That is 12× the longest outage, and it covers a weekend before anyone triages.
- Add a size backstop at 50GB of payload (25M messages). That is about 75GB on disk, or 38% of the disk, which leaves room for other queues, the WAL and the alarm headroom.
- `drop-head` evicts the oldest messages when a cap is hit.

**Config**

Check the backlog first. If it already exceeds the caps, the policy drops the oldest messages immediately:
```
rabbitmqctl list_queues -p prod name type messages message_bytes | grep orders.dlq
```
If you need those messages, shovel them to an archive queue before applying the policy.

Apply the policy:
```
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":259200000,"max-length":25000000,"max-length-bytes":53687091200,"overflow":"drop-head"}' \
  --apply-to queues --priority 10
```

Raise the disk alarm threshold on every node in `rabbitmq.conf`. The default is 50MB, which is too late to react. 20GB is 10% of the disk.
```
disk_free_limit.absolute = 20GB
```

**Caveats for this setup**
- Per-message TTL on a quorum queue is enforced only when a message reaches the head. Messages are FIFO with a uniform TTL, so this is fine, but disk is freed only when Raft segments are truncated. Expect a lag after expiry.
- If the queue was declared with `x-message-ttl` or `x-max-length` arguments, the stricter of argument and policy wins.
- Dropped messages are gone. `orders.dlq` has no dead-letter exchange of its own, so nothing catches them. If you want an audit trail, shovel to an archive queue.

**Monitoring**
- Alert when depth exceeds 50% of the cap (12.5M messages, or 25GB in `message_bytes`). That is your signal that consumers have been down far longer than 6h.
- Alert on a growing oldest-message age. If that age approaches 72h, messages are about to expire unread.
- Alert when free disk on any node falls below 60GB, ahead of the 20GB alarm.
- Check `rabbitmq-diagnostics check_local_alarms` in your health checks.
- Re-check `df` against `message_bytes` after a week to validate the 1.5× overhead assumption, then tune `max-length-bytes`.