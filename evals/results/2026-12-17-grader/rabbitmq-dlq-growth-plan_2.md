⚠️ No connector for RabbitMQ; from training, may lag docs

## Constraints
- Quorum queue on 3.13. Every replica holds the full queue, so each node carries the whole backlog (3 replicas means 3 copies).
- Peak load: 5,000 msg/min × 2 KB = 10 MB/min = 600 MB/h = 14.4 GB/day.
- Worst consumer outage: 6 h × 600 MB/h = 3.6 GB. Raft log and per-message overhead add maybe 30–50%, so plan for about 5 GB.
- Disk: 200 GB per node, shared with the other queues, the Raft WAL and the OS.

## Math
- Without a limit, the DLQ fills 200 GB in about 14 days of sustained peak. Peak is not sustained, but nothing bounds the queue today.
- A 6 h outage needs about 5 GB of retention, so 6 h is the minimum. I chose 72 h so that a weekend outage plus a triage delay still fits. 72 h at sustained peak is 43 GB.
- Byte cap: 40 GiB, about 20% of the disk. That is a hard ceiling that still holds roughly 55 h at sustained peak, and 3 days or more at normal load.

## Config
Use a native policy. It needs no purge job and no consumer change.

```
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":259200000,"max-length-bytes":42949672960,"overflow":"drop-head"}' \
  --apply-to queues --priority 10
```

- `message-ttl` is 72 h in ms.
- `max-length-bytes` is 40 GiB. When it is hit, `drop-head` removes the oldest messages. Quorum queues support `drop-head` and `reject-publish`. `reject-publish` would make dead-lettering fail upstream, so use `drop-head`.
- If the consumer or the declaring app sets `x-message-ttl` or `x-max-length-bytes` as queue arguments, the stricter value wins for TTL and the queue argument wins for the limits. Check with `rabbitmqctl list_policies -p prod` and `rabbitmqctl list_queues -p prod name arguments policy`. Use `set_operator_policy` instead if you need to enforce the cap against app-declared values.

Also add a node-level safety net in `rabbitmq.conf`:
```
disk_free_limit.absolute = 20GB
```
This blocks publishers cluster-wide before the disk fills.

## Before applying
The policy takes effect immediately. It will delete everything already older than 72 h, and anything over 40 GiB, from the head of the queue. That cannot be undone.
1. Check what exists now: `rabbitmqctl list_queues -p prod name messages message_bytes consumers | grep orders.dlq`
2. If the backlog is over the cap or you need the old messages, copy them out first. For example, use a shovel to an archive queue or stream, or consume them to a file. If the old messages are disposable, apply the policy directly.

## Caveats
- Quorum queues expire messages only from the queue head. A message past its TTL stays on disk until it reaches the head.
- Disk space is not freed on expiry. It is freed when Raft log segments are truncated after a snapshot. After applying the policy, expect disk to drop over minutes to hours, not instantly.
- `drop-head` loses messages silently. Any DLQ message that is dropped is gone, so alert before the cap is reached.

## Monitoring
- Alert at `message_bytes` > 20 GB (50% of cap) on `orders.dlq`. This is your early warning that messages are about to be dropped.
- Alert on `consumers == 0` for longer than 1 h. That is the real signal of a down consumer, and your 6 h outages would trip it.
- Alert on node `disk_free` < 50 GB and on the disk-free alarm.
- Review the TTL after the first real outage. If you routinely need to inspect messages older than 72 h, raise the TTL, but keep the byte cap.