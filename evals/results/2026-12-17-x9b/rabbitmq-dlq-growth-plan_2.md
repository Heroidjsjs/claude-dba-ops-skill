⚠️ No connector for RabbitMQ; from training, may lag docs

## Constraints

- Quorum queue on 3.13: every member holds a full copy, so per-node disk is the full queue size. Adding nodes doesn't divide it.
- Peak ingest is 5,000 msg/min × 2 KB = 10 MB/min, or 600 MB/h.
- A 6h consumer outage adds 1.8M msgs, about 3.6 GB.
- If the queue never drains at sustained peak, it grows 7.2M msgs (14.4 GB) per day.
- Without a limit, 200 GB fills in about 14 days at sustained peak.

## Math

| Retention | Msgs at peak | Body bytes |
|---|---|---|
| 6h (outage) | 1.8M | 3.6 GB |
| 24h | 7.2M | 14.4 GB |
| 72h | 21.6M | 43 GB |
| cap 25M msgs | 25M | 50 GB |

With WAL, segments and per-message metadata overhead, expect roughly 20% on top of body bytes. A 50 GB cap is therefore about 60 GB on disk, or 30% of the 200 GB node disk. The rest is left for other queues, WAL churn and the disk alarm margin.

## Config

One policy on the DLQ:

```
rabbitmqctl set_policy -p prod --apply-to queues --priority 10 orders-dlq-retention '^orders\.dlq$' '{"message-ttl":259200000,"max-length-bytes":50000000000}'
```

- **`message-ttl` = 259200000 (72h):** This is 12× the longest known consumer outage, so a 6h outage never loses a message. It's also the normal bound on queue age and size, at most 43 GB at sustained peak. Every message gets the same TTL, so expiry happens in FIFO order at the queue head.
- **`max-length-bytes` = 50000000000 (50 GB):** This backstop binds only if the rate exceeds the peak figure, because 72h at 5k/min stays under it. It caps disk on every node. The default overflow, `drop-head`, discards the oldest messages first.
- **`disk_free_limit.absolute = 20GB` in `rabbitmq.conf`, on every node:** The default limit is far too small for a 200 GB disk. With 20 GB, publishers are blocked while there is still room to recover. This needs a rolling restart, or `rabbitmqctl set_disk_free_limit 20GB` at runtime.

## Before applying

The policy takes effect immediately and cannot be undone. Everything older than 72h, or beyond 50 GB, is dropped at once. Run the check below first. If `message_bytes` is above 50 GB, the oldest excess is deleted on apply.

## Verify, before and after

```
rabbitmqctl list_queues -p prod name type messages message_bytes arguments policy effective_policy_definition | grep orders.dlq
rabbitmqctl list_policies -p prod
```

- **`arguments`:** If the queue was declared with `x-message-ttl` or `x-max-length*`, the declared values interact with the policy, so check that the effective limits are the ones you intended.
- **`policy`:** It must read `orders-dlq-retention`. Only one policy applies per queue, so a higher-priority policy matching `orders.dlq` would replace this one.
- **`effective_policy_definition`:** If it replaces an earlier policy, any keys from that policy (for example `delivery-limit`) are lost.

## Caveats

- Messages that expire or are dropped from the head are lost permanently. The queue has no dead-letter target for them.
- Disk is released only when whole segment files are fully consumed or expired and truncated, so `df` lags behind `messages` after expiry.

## Monitoring

- **Queue size:** Alert when `orders.dlq` `message_bytes` is above 35 GB (70% of the cap). That means the DLQ is filling faster than the peak figure, or expiry is lagging.
- **Backlog age:** Alert on `messages` above 10M for more than 12h. That means consumers have been down or behind for much longer than the 6h outage you've seen.
- **Disk:** Alert on node free space below 40% (80 GB). Page at 25%, which is still above the 20 GB broker block.
- **Disk alarm:** Page on any `disk_free_alarm` or `rabbitmqctl alarms` output.
- **Publisher blocking:** Watch for blocked connections, which show in `rabbitmqctl list_connections name state`.