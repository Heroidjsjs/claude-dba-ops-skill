⚠️ No connector for RabbitMQ; from training, may lag docs

## Constraints
- Quorum queues in 3.13 honor `message-ttl`, `max-length-bytes` and `overflow=drop-head` through policy.
- A quorum queue is replicated, so every member node holds the full queue. Size per node, not per cluster.
- Quorum queue disk is freed by Raft log segment truncation, not per message. After a TTL or drop-head trim, usage falls later and in chunks.

## Math
- Peak inflow: 5,000 msgs/min × 2 KB = 10 MB/min = 600 MB/h.
- Longest consumer outage: 5,000/min × 360 min = 1.8M msgs × 2 KB = 3.6 GB. Retention has to cover this, or messages expire before consumers return.
- 48 h of peak inflow: 600 MB/h × 48 h = 28.8 GB (5,000 × 2,880 min = 14.4M msgs). That is 14.4% of 200 GB. This is a worst case, because it assumes peak rate all 48 h.
- Byte cap: 40 GB, about 1.4× the 48 h peak figure, so the TTL is normally the limiting rule and the cap only catches an abnormal burst. With Raft log overhead on disk (assume up to 1.5×), that is about 60 GB, or 30% of 200 GB. The other 70% stays free for the WAL, other queues and the disk alarm.

## Config
Apply one policy to `orders.dlq` on vhost `prod`:

```
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":172800000,"max-length-bytes":40000000000,"overflow":"drop-head"}' \
  --apply-to queues --priority 10
```

- `message-ttl` = 172800000 ms (48 h): 8× the 6 h outage, so consumers can be down and still catch up. It also bounds the queue at about 28.8 GB at peak.
- `max-length-bytes` = 40000000000: hard ceiling per node, so a burst above the 5k/min peak cannot fill the 200 GB disk.
- `overflow` = `drop-head`: oldest messages go first and publishers never block. Blocking publishers would stall the DLX path of `orders`.
- Do not set a DLX on `orders.dlq`. Anything dropped there is gone.

Verify:
```
rabbitmqctl list_queues -p prod name type policy effective_policy_definition messages message_bytes
```

## Caveats
- Anything older than 48 h, or beyond 40 GB, is deleted without a trace. Anyone who needs those messages must replay within 48 h.
- Disk drops lazily after expiry, so `df` will lag the message count.

## Monitoring
- Queue depth `rabbitmq_queue_messages{queue="orders.dlq"}`: alert above 3.6M (the 6 h outage volume) and page above 10M (about 2.8 days of peak at the 2 KB average).
- Queue bytes `message_bytes`: alert at 30 GB, 75% of the cap. Reaching the cap means drop-head is already discarding.
- Node disk: alert at 60% used on `/var/lib/rabbitmq`. Keep `disk_free_limit.absolute` at a few GB, since RabbitMQ blocks all publishers once free disk falls below it.
- Consumer count on `orders.dlq`: alert at 0 for more than 1 h, well before the 48 h TTL starts discarding.