⚠️ No connector for RabbitMQ; from training, may lag docs

## Plan: retention for `orders.dlq` (vhost `prod`)

**Constraints**
- Quorum queue on 3.13. Every replica holds a full copy, so one queue's data counts against the disk of each member node.
- The cause of the unbounded growth is that no TTL or length limit is set. Add both to the queue through a policy.

**Math (peak 5k msg/min × 2 KB)**

| Window | Messages | Payload |
|---|---|---|
| 1 min | 5,000 | 10 MB |
| 1 h | 300,000 | 0.6 GB |
| 6 h (consumer outage) | 1.8 M | 3.6 GB |
| 24 h | 7.2 M | 14.4 GB |
| 72 h | 21.6 M | 43.2 GB |
| Disk fill (200 GB) | 20 M min of peak | about 14 days, with the queue alone using the whole disk |

A 6-hour outage needs about 3.6 GB. Holding 72 h gives roughly 12× headroom over that and leaves time to inspect and replay on a weekend.

**Config values**
- `message-ttl`: 72 h = 259200000 ms.
- `max-length-bytes`: 50 GB = 53687091200. This is 25% of the disk and about 3.5 days at peak. It covers a peak burst that outruns the TTL.
- Overflow: keep the default `drop-head`. When the cap is hit, the oldest messages are dropped. `reject-publish` would make the DLQ refuse dead-lettered messages, which is worse than losing the oldest.
- The policy sets only these two limits and leaves other queue arguments alone.

```bash
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":259200000,"max-length-bytes":53687091200}' \
  --apply-to queues --priority 10
```

Verify with `rabbitmqctl list_policies -p prod` and `rabbitmqctl list_queues -p prod name messages message_bytes`.

**Caveats**
- `max-length-bytes` counts message body bytes only. Raft WAL and segment overhead come on top, so the 25% cap leaves room for it. Keep the cap at or below 25% of disk.
- If the queue is declared with its own `x-message-ttl` or `x-max-length-bytes`, the lower value of the argument and the policy wins.
- Expired messages are only removed once they reach the head of the queue. Disk is freed after Raft segment files roll, so the existing backlog may take some time to shrink on disk after you apply the policy.
- Messages dropped by `drop-head` or TTL are lost for good. Replay or export anything you need before applying the policy.
- Set `disk_free_limit.absolute = 20GB` in `rabbitmq.conf` as a backstop. Otherwise the broker blocks publishers at the default limit, which is much lower.

**Monitoring**
- Alert when `orders.dlq` message_bytes exceeds 30 GB (60% of the cap).
- Alert when the DLQ has had no consumer for more than 4 h, which is before the 6 h outage reaches its worst case.
- Alert when free disk on any node falls below 40%.
- Alert on a sustained DLQ publish rate above 5k msg/min. That points to an upstream failure rather than the DLQ, so fix it at the source.