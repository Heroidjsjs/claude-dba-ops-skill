⚠️ No connector for RabbitMQ; from training, may lag docs

## Constraints
- Quorum queue `orders.dlq` on vhost `prod`, RabbitMQ 3.13. Every replica node stores the full queue, so the queue's size is used on each node.
- Peak inflow is 5k msg/min × 2 KB = 10 MB/min = 600 MB/h = 14.4 GB/day.
- The longest consumer outage is 6h, which is 3.6 GB at peak.
- Disk is 200 GB per node. If free space drops below `disk_free_limit`, the disk alarm blocks publishers across the cluster. The default limit is 50 MB, which is too low to give you any warning.

## Math and decisions
- **Retention floor:** it must cover the 6h outage plus time to drain and inspect. I'd use 72h. That's about 3 days to triage dead letters, and it covers a weekend outage.
- **Size cap:** 72h at sustained peak is about 43 GB, which is unlikely in practice. Cap the queue at 40 GiB, about 20% of the disk. That leaves room for Raft WAL and segment overhead, which lag behind logical size, and for other queues, logs and the disk alarm margin.
- **Overflow:** keep `drop-head`, the default. The oldest dead letters are dropped when a limit is hit, and publishers are never blocked. `reject-publish` on a DLQ would push the problem back onto the source queues.
- **Mechanism:** a policy using native TTL and length limits. No purge job is needed. Per-queue `message-ttl` and `max-length-bytes` are both supported on quorum queues in 3.13.

## Step 1: check the current backlog first
Applying the policy drops anything older than 72h, or over 40 GiB, straight away. That can't be undone. If you need those messages, archive them first (for example with a shovel to another queue or cluster).

```
rabbitmqctl list_queues -p prod name messages message_bytes consumers --formatter pretty_table | grep orders.dlq
```

If `message_bytes` is under 40 GiB, you can apply the policy safely, because only messages older than 72h are dropped.

## Step 2: apply the policy
```
rabbitmqctl set_policy -p prod --apply-to queues --priority 10 orders-dlq-retention '^orders\.dlq$' '{"message-ttl":259200000,"max-length-bytes":42949672960,"overflow":"drop-head"}'
```

- `259200000` ms = 72h.
- `42949672960` bytes = 40 GiB.
- Use a higher priority than any existing policy that matches the queue. Only one policy applies per queue, so a competing policy would silently override this one.
- If the queue was declared with its own `x-message-ttl` or `x-max-length-bytes` arguments, those take precedence over the policy for the same key, and the smaller value wins. Check `rabbitmqctl list_queues -p prod name arguments policy`.

## Step 3: disk headroom in `rabbitmq.conf`
```
disk_free_limit.absolute = 20GB
```

This needs a node restart, or you can change it at runtime with `rabbitmqctl set_disk_free_limit 20GB`. Do rolling restarts if you go the config route.

## Step 4: verify
```
rabbitmqctl list_policies -p prod
rabbitmqctl list_queues -p prod name policy messages message_bytes
```

## Caveats
- **Disk reclaim lags:** after TTL expiry or head-drop, disk is only freed when the Raft log segments are truncated or snapshotted, so `df` can trail `message_bytes` for a while. Size alerts on `df`, not on the queue's logical size.
- **TTL expiry is head-only:** quorum queues expire messages from the head. With one uniform TTL and FIFO order this is fine.
- **Dropped messages are gone:** there's no further DLX on the DLQ. If compliance needs more than 72h of history, add a consumer that archives to S3 or a database. Don't raise the cap.

## Monitoring
- Alert at `message_bytes` > 20 GiB (50% of the cap). This means consumers have been down or lagging for more than 30h at peak, which is well past your 6h norm.
- Alert at consumers = 0 for more than 1h.
- Alert at node disk free < 40%.
- Alert on `rabbitmq_disk_space_available_bytes` approaching `disk_free_limit`. Use the Prometheus plugin.