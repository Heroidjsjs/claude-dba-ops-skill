⚠️ No connector for RabbitMQ; from training, may lag docs

## Constraints
- Every replica of a quorum queue stores the full queue. Queue size is therefore per-node disk use, whatever the replica count.
- Dead-lettering from `orders.dlq` itself has no target, so messages removed by TTL or `drop-head` are deleted for good.
- Quorum queues in 3.13 support `message-ttl`, `max-length-bytes` and `overflow=drop-head` as policy keys. A policy applies to the existing queue without redeclaring it.

## Math
- Peak ingest: 5,000/min × 60 = 300,000 msgs/h × 2 KB = 600 MB/h.
- 6 h outage: 5,000 × 360 = 1.8M msgs × 2 KB = 3.6 GB.
- Peak sustained for a day: 600 MB × 24 = 14.4 GB/day. 200 GB ÷ 14.4 GB/day ≈ 13.9 days until the disk is full, with no retention.
- TTL 48 h at peak: 600 MB × 48 = 28.8 GB (14.4% of disk), about 8× the 6 h outage backlog.
- Byte cap 40 GB = 20% of 200 GB, which leaves 160 GB for other queues, WAL and Raft segment overhead. At peak, 40 GB ÷ 600 MB/h ≈ 67 h, so the TTL always triggers first and the cap is only a backstop for bursts above peak.

## Config
```
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":172800000,"max-length-bytes":40000000000,"overflow":"drop-head"}' \
  --apply-to queues --priority 10
```
- `message-ttl` = 172,800,000 ms (48 h): holds a 6 h outage plus time to triage and replay, and keeps the queue at about 29 GB at peak.
- `max-length-bytes` = 40,000,000,000: hard ceiling per node, so a runaway producer can't fill the 200 GB disk.
- `overflow` = `drop-head`: when the cap is hit, the oldest messages go first and publishers to the DLQ are never blocked or rejected.
- `--priority 10`: wins over any lower-priority policy that matches the same name.

Verify:
```
rabbitmqctl list_queues -p prod name type policy effective_policy_definition messages message_bytes arguments
```

## Caveats
- Messages older than 48 h are deleted, whether or not they were consumed. Replay or archive anything you need within that window.
- Hitting the byte cap deletes the oldest messages even if they are younger than 48 h.
- Quorum queues free disk only when Raft segment files are truncated. `messages` can drop before `df` does, so expect lag.

## Monitoring
- Alert on `rabbitmq_queue_messages{queue="orders.dlq"}` and `rabbitmq_queue_messages_bytes`: warn above 30 GB, which is 75% of the cap.
- Alert if the DLQ shows `drop-head` activity (messages falling while the consumer count is 0). That means the cap, not the TTL, is dropping messages.
- Alert on node disk above 60% used (120 GB). The free-disk alarm blocks all publishers on the node, not just the DLQ.
- Alert on consumer count = 0 for more than 6 h, since the longest normal outage is 6 h.