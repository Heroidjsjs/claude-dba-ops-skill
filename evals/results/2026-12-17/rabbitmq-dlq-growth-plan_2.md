⚠️ No docs connector was available, so this comes from training and may lag the 3.13 docs. Check that `max-length-bytes` and `message-ttl` are supported on quorum queues in 3.13 before you apply it.

## Constraints
- The queue is `orders.dlq` on vhost `prod`. It is a quorum queue, so every replica stores the full queue. With 3 replicas, each node holds its own copy of the data.
- Nothing bounds the queue today. Without a policy it only grows.
- The 200 GB disk on each node is shared with other queues, the WAL, logs and Mnesia. If free space drops below `disk_free_limit`, RabbitMQ raises a disk alarm and blocks all publishers cluster-wide, not only this queue.

## Math
- Peak rate is 5k msgs/min × 2 KB = **10 MB/min**, which is 600 MB/h and 14.4 GB/day if the peak never stops.
- A 6h consumer outage adds about 1.8M msgs, or **~3.6 GB**. That is the minimum the queue must absorb without loss.
- A 7-day TTL alone would allow about 100 GB at sustained peak. That is half the disk, so TTL cannot be the only limit.
- A byte cap of 20 GB holds about 33h of peak traffic, which is 5× the longest outage. On disk it will be larger than 20 GB (I believe the cap counts body bytes only; that is unverified). Budget about 30 GB per node.

## Config
Use an operator policy so application-side `x-arguments` can't override it. It applies at runtime with no redeclare and no downtime.

```bash
rabbitmqctl set_operator_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":259200000,"max-length-bytes":21474836480}' \
  --apply-to queues --priority 10
```

- **TTL:** 3 days (259200000 ms). It covers a long weekend outage plus time to triage. Raise it to 7d (604800000) if you need longer, and the byte cap still bounds disk.
- **Byte cap:** 20 GiB. The default `overflow` of `drop-head` discards the oldest messages first.
- **Don't use `reject-publish` on a DLQ.** It makes the dead-lettering queue fail or drop the message, and you would lose the newest failures instead of the oldest.
- **Global disk guard:** set `disk_free_limit.absolute = 30GB` in `rabbitmq.conf`. The default of 50 MB is far too low for this workload. This needs a rolling restart of the nodes.

## Caveats
- **TTL expiry is lazy.** Expired messages are only dropped once they reach the head of the queue, so the queue length can briefly exceed what the TTL implies.
- **Disk is reclaimed late.** Quorum queues free space only after the Raft log truncates and the WAL/segment files are deleted. Expect a lag after drops or consumption, and don't read a flat disk graph right after applying the policy as failure.
- **The first run drops data.** If the queue already holds more than 20 GB, applying the policy discards the oldest messages immediately. Before you apply it, check the current size, and export or shovel the backlog if it matters:
  ```bash
  rabbitmqctl list_queues -p prod name messages message_bytes
  ```
- **Check the result.** `rabbitmqctl list_operator_policies -p prod` shows the policy, and the management UI shows it as an operator policy on the queue.

## Monitoring
- Alert at 50% of the cap: `rabbitmq_queue_messages_bytes{queue="orders.dlq"}` above 10 GB.
- Alert on `rabbitmq_disk_space_available_bytes` below 60 GB per node, and on any disk alarm.
- Alert when the DLQ message count keeps rising for more than 6h. That means the consumers are down or the failure rate is high, and retention only hides it.
- Page when the cap starts dropping messages, because that means data is being lost. One way is to alert if the queue sits at the cap for more than 15 min.