⚠️ No connector for RabbitMQ; from training, may lag docs

**Assumption:** a quorum queue replicated to every node (3), so each node holds a full copy of `orders.dlq` on its own 200 GB disk.

**Constraints**
- The queue has no limits today, so only consumers drain it.
- Consumers can be down for 6 h.
- Disk is 200 GB per node.
- If a node hits the disk alarm, RabbitMQ blocks publishers cluster-wide, and that would hit `orders` publishers, not just the DLQ.

**Math** (payload only, at the 5k/min peak)
- 5,000 msgs/min × 2 KB = 10 MB/min = 600 MB/h = 14.4 GB/day.
- The 6 h outage backlog is 1.8M msgs (5,000/min × 360 min), about 3.6 GB.
- 24 h at peak is 7.2M msgs, about 14.4 GB.
- 48 h at peak is 14.4M msgs, about 29 GB.
- Raft log and segment overhead plus lagging space reclaim could roughly double the on-disk figure, which is my estimate. I set the cap at about 10% of the disk, 20 GB, so even 2× overhead is 40 GB (20% of disk).

**Config values**
- `message-ttl`: 48 h (172,800,000 ms). This covers the 6 h outage about 8 times over and leaves two days to inspect failures.
- `max-length`: 10,000,000 msgs. This is the hard cap, about 20 GB at 2 KB. Sustained peak reaches it in about 33 h, so it only binds in a prolonged incident.
- `max-length-bytes`: 21,474,836,480 (20 GiB), as a second guard if message sizes grow.
- `overflow`: leave the default `drop-head`, which drops the oldest messages first. Quorum queues don't support `reject-publish-dlx`. Dead-lettering into this queue is at-most-once anyway, so rejecting publishes wouldn't preserve anything.

```bash
# 1. Check for an existing policy on this queue. Only one policy applies per queue, so a conflict silently wins.
rabbitmqctl list_policies -p prod

# 2. Check the current depth. The limits trim the existing backlog immediately.
rabbitmqctl list_queues -p prod name messages message_bytes | grep orders.dlq

# 3. Apply the policy.
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":172800000,"max-length":10000000,"max-length-bytes":21474836480}' \
  --apply-to queues --priority 10
```

**Caveats for this setup**
- If step 2 shows more than 10M msgs or older than 48 h, the policy drops the excess and expired messages as soon as it applies. Drain or copy what you need first, for example with a Shovel to a temporary queue. That drop can't be undone.
- Disk space is released only when Raft segment files are truncated, so free space lags behind expiry and drops. Don't expect disk to fall the moment the policy applies.
- Policy limits apply per queue, not per node. All 3 replicas hold the same data, so the sizing above applies to each node.
- Set `disk_free_limit.absolute = 30GB` in `rabbitmq.conf`. The 50 MB default blocks publishers too late to react.

**Monitoring**
- Alert on `rabbitmq_queue_messages{queue="orders.dlq"}` above 5M. That is half the cap, so someone acts before `drop-head` starts discarding.
- Alert when the DLQ consumer count (`rabbitmq_queue_consumers`) stays at 0 for more than 1 h, which is 1/6 of the 6 h outage window.
- Alert on node disk free below 100 GB (50%) and on any `disk_free_alarm`.
- Track the queue's message age or the `drop-head` rate. Silent drops mean the cap is too low or consumers are down too long.