⚠️ No connector for RabbitMQ; from training, may lag docs

## Constraints
- Quorum queue on RabbitMQ 3.13, replicated, so every member node holds a full copy of the queue on its 200 GB disk.
- Consumers are down up to 6 h, but nothing in the DLQ needs to survive longer than a triage window.
- Nothing bounds the queue today, so a bound has to come from the broker.

## Math (peak rate, 5k msg/min × 2 KB)
| Window | Messages | Body bytes |
|---|---|---|
| 1 h | 300k | 0.6 GB |
| 6 h (consumer outage) | 1.8M | 3.6 GB |
| 24 h | 7.2M | 14.4 GB |
| 72 h | 21.6M | 43 GB |
| 7 d | 50.4M | 101 GB, which is 50% of the disk for one queue |

These figures assume peak the whole time, so they are a worst case. Raft log and WAL overhead add to the body bytes, and `max-length-bytes` counts only the bodies. Plan on about 1.3× the body size on disk.

## Recommendation
Set a 72 h TTL as the retention rule and a byte cap as the hard ceiling. The TTL covers a weekend of triage and a 6 h consumer outage many times over. At worst-case peak, 72 h is about 43 GB of bodies, or about 56 GB on disk. That is roughly 28% of the disk, which leaves room for other queues, WAL and the disk alarm. The cap of 40 GB (about 52 GB on disk) cuts in only if the failure rate stays at peak for the whole 72 h.

```
rabbitmqctl -p prod set_policy orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":259200000,"max-length-bytes":40000000000,"overflow":"drop-head"}' \
  --apply-to queues --priority 10
```

- Use a policy rather than queue arguments. It can be changed without redeclaring the queue.
- If the app declares `x-message-ttl` or `x-max-length-bytes` on the queue, the lower value of the two wins.
- `drop-head` evicts the oldest messages first, so the newest failures are always kept. It is silent, so the alerts below matter.
- Don't use `reject-publish`. It would push back on the dead-lettering queues instead of bounding this one.

## Before applying (the purge is irreversible)
The policy takes effect on the existing backlog. Anything older than 72 h or beyond 40 GB is dropped, with no undo.
1. Run `rabbitmqctl -p prod list_queues name messages message_bytes` and `rabbitmqctl -p prod list_policies` to see the current size and any policy already matching `orders.dlq`.
2. If the current backlog holds messages you may need, archive them first. Use a Shovel to a holding queue or a consumer that writes to storage.
3. Apply the policy, then confirm with `rabbitmqctl -p prod list_policies`. `list_queues name policy messages message_bytes` should show `policy = orders-dlq-retention` and a falling message count.

## Monitoring
- Alert on `orders.dlq` message bytes above 30 GB (75% of the cap). That means the failure rate is sustained and messages are being evicted by the cap, not by age.
- Alert on `orders.dlq` consumers at 0 for more than 1 h. The TTL clock keeps running while consumers are down.
- Alert on node `disk_free` below 25%. Set `disk_free_limit.absolute = 20GB` in `rabbitmq.conf` so the disk alarm blocks publishers well before the disk fills. The default is only 50 MB.
- A DLQ ingest rate sustained above the planned 5k msg/min is an application problem. Retention only limits the damage.