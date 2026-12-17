⚠️ No connector for RabbitMQ; from training, may lag docs

## Constraints
- Quorum queue on 3.13: each member holds a full copy, so every node carries the whole queue. Size against one node's 200GB.
- Peak is 5k msgs/min at 2KB each. Consumers can be down for 6h.
- Native policy (`message-ttl` + `max-length-bytes`) is enough. No purge job is needed.

## Math (peak rate sustained)
| Window | Msgs | Size per node |
|---|---|---|
| 1 min | 5,000 | 10 MB |
| 1 h | 300,000 | 0.6 GB |
| 6 h (outage) | 1.8M | 3.6 GB |
| 24 h | 7.2M | 14.4 GB |
| 72 h | 21.6M | 43 GB |

- Disk budget for this queue: about 20% of 200GB, which is 40GB. That leaves room for the WAL, segment overhead, other queues and the disk alarm margin.
- 40GB at 2KB is about 20M msgs, or about 66h at sustained peak.

## Config values
- **TTL: 72h.** It covers a 6h outage 12 times over, and gives a long window to replay or inspect.
- **Size cap: 40GB** (`42949672960` bytes). It is a hard backstop in case peak rate or message size grows.
- **Overflow: default `drop-head`.** The oldest messages are dropped, so the DLQ never rejects dead-lettered messages from `orders`.

```
rabbitmqctl list_policies -p prod
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' '{"message-ttl":259200000,"max-length-bytes":42949672960}' --apply-to queues --priority 10
rabbitmqctl list_policies -p prod
```

## Caveats
- Only one policy applies per queue. Run `list_policies` first. If another policy matches `orders.dlq` at a higher priority, merge these keys into it.
- Arguments set at queue declaration (`x-message-ttl`, `x-max-length-bytes`) override the policy. If the app declares them, the policy has no effect for those keys.
- Quorum queue TTL is applied at the head of the queue, and disk is freed only when whole segment files are fully consumed or truncated. Usage can lag expiry, so don't expect an instant drop after applying the policy.
- `drop-head` loses the oldest dead letters silently. If 72h is too short to triage, raise the TTL and cap together. At 5k msgs/min, 40GB holds only about 66h, so a longer TTL also needs a bigger byte cap.

## Monitoring
- Alert when queue depth `rabbitmq_queue_messages{queue="orders.dlq"}` exceeds 10M, about half the cap.
- Alert on a sustained positive growth rate over 12h.
- Alert on node free disk below 100GB. Also set `disk_free_limit.absolute = 20GB` so the broker raises its disk alarm before the disk fills.
- Check `rabbitmq_disk_space_available_bytes` per node.
- Check queue size with `rabbitmqctl list_queues -p prod name messages message_bytes`.