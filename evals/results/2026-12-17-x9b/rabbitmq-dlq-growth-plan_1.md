⚠️ No connector for RabbitMQ; from training, may lag docs

## Constraints
- Quorum queue replicas are full copies, so every node holds the entire `orders.dlq` backlog and its 200 GB disk is the limit.
- A 6 h consumer outage is the longest gap to cover. The outage is covered if retention is longer than 6 h plus the time humans need to triage.
- Native policy keys `message-ttl` and `max-length-bytes` work on quorum queues in 3.13. Use them instead of a purge job.

## Math
- Peak rate is 5,000 msg/min × 2 KB = 10 MB/min = 600 MB/h.
- A 6 h outage backs up 1.8 M msgs, or about 3.6 GB.
- Peak growth is 14.4 GB/day, so 200 GB fills in about 14 days. That assumes peak all day, so real growth is lower.
- 72 h at peak is 21.6 M msgs, or about 43 GB.

## Config
Apply it as an operator policy, so a queue's own `x-message-ttl` or `x-max-length-bytes` can't loosen it. The broker enforces the smaller of the two values.

```bash
rabbitmqctl set_operator_policy -p prod --apply-to queues orders-dlq-retention '^orders\.dlq$' '{"message-ttl":259200000,"max-length-bytes":64424509440}' --priority 10
```

- `message-ttl` = 259200000 ms (72 h). It is 12× the longest outage, which leaves time to triage and replay. It is also the normal limit, since 72 h at peak is only about 43 GB.
- `max-length-bytes` = 64424509440 (60 GiB). It is a hard cap for when the TTL isn't enough, such as a sustained flood. With Raft log and WAL overhead the on-disk size should reach roughly 80 GB. That is about 40% of the disk and leaves room for segment compaction and other queues.
- Overflow stays at the default `drop-head`. Don't use `reject-publish` here. It would make the dead-lettering queues fail to publish and could push messages back into their source queues.

## Caveats
- Applying the policy takes effect on the existing backlog. Anything older than 72 h, or beyond the newest 60 GiB, is dropped for good. Check `message_bytes` first.
- Under `max-length-bytes`, the oldest messages are lost without a trace once the cap is hit.
- Disk is freed only when Raft segments are truncated after a snapshot. Usage drops with a delay, not the moment messages expire.
- Expiry happens at the head of the queue, so all messages need the same TTL.

## Verify
This also shows any declared x-args or other policy that could override the new one:

```bash
rabbitmqctl list_queues -p prod name type arguments policy operator_policy effective_policy_definition messages message_bytes consumers
```

## Monitoring
- Alert when `message_bytes` for `orders.dlq` passes 30 GB (50% of the cap). That means the TTL isn't keeping up.
- Alert when `consumers` is 0 for more than 1 h. That is the early warning before a 6 h gap.
- Alert on node disk usage above 60% and on the `disk_free` alarm, on every node.