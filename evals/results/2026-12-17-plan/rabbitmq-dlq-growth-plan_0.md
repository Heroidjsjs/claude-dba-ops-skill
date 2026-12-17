⚠️ No connector for RabbitMQ; from training, may lag docs

**Assumption:** `orders.dlq` has 3 replicas, one per node. Each node holds a full copy of the queue.

## Constraints
- Quorum queues keep every message in the Raft log on every replica, so queue size is the same on each node.
- Quorum queues have no lazy mode or other way to shed disk. Only TTL, max-length and purge remove data.
- The backlog is only bounded by the 6h consumer outage window, and nothing caps it today.

## Math
| Window | Msgs | Payload |
|---|---|---|
| 1 min at peak | 5k | 10 MB |
| 1 h | 300k | 0.6 GB |
| 6 h (longest outage) | 1.8M | 3.6 GB |
| 24 h at peak | 7.2M | 14.4 GB |
| 48 h at peak | 14.4M | 28.8 GB |

Budget about 1.5× payload for per-message and Raft overhead. 48h is then about 43 GB per node, or about 22% of the 200 GB disk. That leaves room for the WAL, other queues and the disk alarm.

## Config values
Retention is 48h. That is 8× the longest outage, so consumers can be down for 6h and still have 42h to drain before data expires.

The size cap is 30 GiB of payload, about 50h at peak. It is a hard ceiling in case the TTL is not enough.

```
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":172800000,"max-length-bytes":32212254720,"overflow":"drop-head"}' \
  --apply-to queues --priority 10
```

`overflow: drop-head` drops the oldest message when the cap is hit. I chose it over `reject-publish` because with `reject-publish` a full DLQ pushes back on the source queues, and `orders` would stall.

Raise the disk alarm threshold. The 50 MB default is far too low for 200 GB disks. In `rabbitmq.conf`:
```
disk_free_limit.absolute = 20GB
```

## Caveats
- **Dropped messages are gone.** Anything older than 48h, or beyond 30 GiB, is deleted silently. If you need those messages, archive them before they age out.
- **Disk frees late.** Space comes back when Raft segments are truncated, not the moment messages expire. Expect a lag after the policy takes effect.
- **Existing backlog.** I'm not sure the TTL applies retroactively to messages already in a quorum queue. The size cap does apply as soon as it is enforced. Run the size check below after applying the policy. If the queue is still over 30 GiB, export it before any purge, because a purge is irreversible.
- **Persistent growth.** If the queue still hits the cap, the cause is upstream. Look at why messages are dead-lettered, because a larger TTL won't fix that.

## Monitoring
- Size and consumers, per node: `rabbitmqctl list_queues -p prod name messages message_bytes consumers | grep orders.dlq`
- Alert on `messages > 10M`. That is about 70% of the cap.
- Alert on `consumers = 0` for more than 1h. That fires before the 6h outage threshold.
- Alert when `message_bytes` stays above 25 GiB. It means the cap is close and drop-head is about to start.
- Alert on `disk_free < 40 GB` on any node, and on any `rabbitmqctl status` disk alarm.
- Review the policy and the 48h value if peak rate or message size grows by more than 50%.