⚠️ No connector for RabbitMQ; from training, may lag docs

**Constraints**
- Peak inflow is 5,000 msg/min × 2 KB = 10 MB/min, or 600 MB/h.
- A 6h consumer outage adds 1.8M msgs, about 3.6 GB.
- Sustained peak is 14.4 GB/day (7.2M msgs/day). Unbounded, that fills 200 GB in about 14 days, less once Raft WAL and segment overhead count.
- A quorum queue stores a full copy on every member node. The cap applies per node, and the disk budget is per node.

**Math and values**

| Setting | Value | Reason |
|---|---|---|
| `message-ttl` | `172800000` (48h) | 8× the 6h outage. Worst case is 48h × 600 MB/h = 28.8 GB (14.4M msgs), about 14% of a 200 GB disk. That leaves room for Raft overhead and other queues. |
| `max-length-bytes` | `42949672960` (40 GiB) | Hard ceiling if inflow exceeds the estimate. It is about 20% of the disk and sits above the 29 GB TTL worst case, so TTL is the normal limiter and the cap only matters in a surge. |
| `overflow` | default `drop-head` | Drops the oldest message at the cap, so publishers to the DLQ never block. |

Apply it as a policy, not as `x-arguments`. Policies can change without redeclaring the queue.

```
rabbitmqctl list_queues -p prod name type messages message_bytes policy operator_policy arguments --formatter pretty | grep -E 'name|orders\.dlq'
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' '{"message-ttl":172800000,"max-length-bytes":42949672960}' --apply-to queues --priority 10
rabbitmqctl list_queues -p prod name messages message_bytes policy operator_policy arguments --formatter pretty | grep -E 'name|orders\.dlq'
```

Run the first command before applying anything. The `policy`, `operator_policy` and `arguments` columns show whether another policy or a declared `x-message-ttl` or `x-max-length-bytes` already applies. Only one policy applies per queue, and the highest priority wins. A queue argument combines with the policy by taking the lower value.

Set a disk alarm well above the 50 MB default in `rabbitmq.conf`, so publishers block while there is still room to act:
```
disk_free_limit.absolute = 20GB
```

**Caveats**
- Applying the policy deletes everything older than 48h right away, and that data is unrecoverable. If you need those messages, shovel or consume them first.
- At the cap, `drop-head` silently discards the oldest messages. Consumers will not see them.
- Quorum queues reclaim disk only when Raft segment files are fully released after snapshots. `message_bytes` can drop before the filesystem usage does, so size the alerts on disk, not just on queue depth.
- Expired messages in a quorum queue are removed only as they reach the head of the queue. That is fine for a uniform 48h TTL.

**Monitoring**
- Alert on `rabbitmq_queue_messages_bytes{queue="orders.dlq"}` above 30 GB. That is TTL worst case plus a margin, and it means the cap is close.
- Alert when node disk usage on the data mount exceeds 60%.
- Alert on `rabbitmq_disk_space_available_bytes` below 2× `disk_free_limit`.
- Alert on consumer count on `orders.dlq` equal to 0 for more than 4h, which is before the 6h outage pattern fills much of the backlog.
- Review the 48h value if DLQ inflow stays above 5k msg/min or if messages grow past 2 KB.