⚠️ No connector for RabbitMQ; from training, may lag docs

## Constraints
- Quorum queue on 3.13. Every member holds a full copy, so each node stores the whole queue.
- Disk is 200 GB per node. The disk alarm blocks all publishers cluster-wide, not only this queue.
- Consumers can be down 6 h, so retention must cover at least that outage plus time to fix and replay.
- `orders.dlq` holds the messages that failed everywhere else, so anything dropped is lost for good.

## Math
- 5k msg/min × 2 KB = 10 MB/min = 600 MB/h = 14.4 GB/day at sustained peak.
- A 6 h outage at peak adds about 3.6 GB. That is small, so the outage is not the sizing driver.
- Raft WAL, segment files and per-message metadata add overhead. Budget about 1.5× the body bytes.
- Disk budget for this queue is about 40 GB of body bytes, which is about 60 GB on disk, or 30% of 200 GB. The rest is left for other queues, the WAL, and the free-space headroom below.
- 40 GB / 14.4 GB/day gives about 2.8 days at constant peak. Real traffic is below peak, so a 3-day TTL normally fires first and the byte cap is the safety net.

## Config
Use a policy, not a purge job. Both limits are native queue arguments:

```
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":259200000,"max-length-bytes":42949672960,"overflow":"drop-head"}' \
  --apply-to queues --priority 10
```

- `message-ttl` is 3 days in ms, which is 12× the 6 h outage window.
- `max-length-bytes` is 40 GiB. With `drop-head`, the oldest messages are dropped first.
- Quorum queues don't support `reject-publish-dlx`, and `drop-head` fits a DLQ. Don't set a `dead-letter-exchange` on this queue, because dropped messages would be re-dead-lettered.
- Run `rabbitmqctl list_policies -p prod` first. Only one policy applies per queue, so a higher-priority match would shadow this one.
- Policies are not retroactive on declaration args, but they do apply to messages already in the queue.
- Also set `disk_free_limit.absolute = 20GB` in `rabbitmq.conf` (the default is 50 MB). This gives headroom for WAL and segment growth before the alarm fires.

## Caveats and monitoring
- TTL expiry on quorum queues happens at the queue head. Disk is only reclaimed once Raft segments are truncated, so usage lags expiry. Expect the first drop in disk usage hours after the policy is applied, not immediately.
- If a backlog already exceeds 40 GB, `drop-head` will trim it as soon as the policy applies. Archive first if you need that data.
- If 3 days is too short for investigation, archive before expiry instead of raising the TTL. For example, a consumer that writes to S3 or a DB before the message ages out.
- Alert on `rabbitmq_queue_messages{queue="orders.dlq"}`, on the queue's disk footprint on each node, and on `node_disk_free` below 50% of the 200 GB disk.
- Alert on the DLQ publish rate staying above about 1k msg/min for more than 30 min. A growing DLQ means an upstream bug, and retention only limits the damage.