⚠️ No connector for RabbitMQ; from training, may lag docs

## Constraints
- Quorum queue on 3.13 is replicated, so every replica node holds the full queue. Disk per node equals queue size, not queue size divided by nodes.
- Consumers can be down for 6h, so retention must be well above 6h. Triage time on top of that decides the rest.
- Use native policy limits (`message-ttl`, `max-length-bytes`) instead of a purge job.

## Math
| Window | Msgs | Bytes (2KB each) |
|---|---|---|
| 1 min at peak | 5k | 10 MB |
| 1 h at peak | 300k | 600 MB |
| 6 h outage at peak | 1.8M | 3.6 GB |
| 72 h at sustained peak (worst case) | 21.6M | 43 GB |
| 200 GB at sustained peak | 100M msgs | about 14 days, with no headroom |

Quorum queues add Raft log, WAL and segment overhead. Reclaim also lags, so budget about 1.5× the body bytes on disk. The 30 GB body cap below is therefore about 45 GB on disk, roughly 22% of 200 GB. That leaves room for other queues, the WAL and the disk alarm.

## Config values
- **TTL 72h** (`259200000` ms). It covers the 6h outage 12 times over and a weekend of triage. If the 3.6 GB per outage is the only concern, 24h also works.
- **`max-length-bytes` 30 GB** (`30000000000`). It is a hard ceiling if TTL isn't enough, for example during a poison-message storm.
- **`overflow: drop-head`.** It drops the oldest message. `reject-publish` would push back on the source queues' dead-lettering and risk losing live traffic or blocking them.

```bash
# 1. dry-run: current size. If message_bytes > 30e9, applying the policy drops the oldest messages at once.
rabbitmqctl list_queues -p prod name type messages message_bytes consumers | grep orders.dlq

# 2. apply
rabbitmqctl set_policy -p prod --apply-to queues orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":259200000,"max-length-bytes":30000000000,"overflow":"drop-head"}'

# 3. verify
rabbitmqctl list_policies -p prod
rabbitmqctl list_queues -p prod name policy effective_policy_definition | grep orders.dlq
```

If step 1 shows more than 30 GB or more than 72h of backlog, the policy deletes the excess irreversibly. If you need that data, drain or shovel it to another queue first.

Add a node-level safety net in `rabbitmq.conf`. It makes the broker block publishers before the disk fills, instead of crashing:
```ini
disk_free_limit.absolute = 30GB
```

## Caveats
- **Disk space comes back late.** Quorum queues free disk only when whole segment files contain no live messages and a snapshot has been taken. After the policy applies, expect the drop in `df` to take minutes to hours. Don't judge it by the first reading.
- **TTL expiry happens at the head of the queue.** That suits a FIFO DLQ. Expired messages deeper in the queue stay counted until they reach the head.
- **A TTL or max-length argument set on the queue itself combines with the policy.** The stricter value wins. Check `effective_policy_definition` and any `x-message-ttl`/`x-max-length` args set at declare time.
- **Dropped messages are not recoverable.** There is no second DLQ here. Where audit matters, copy messages out with a consumer or shovel to storage within 72h.

## Monitoring
Alert on these:
- `orders.dlq` `message_bytes` above 20 GB, or messages above 10M. The policy is about to start dropping.
- DLQ ingress rate above 1k/min for 15 min. Something upstream is failing, which matters more than disk.
- `consumers = 0` for more than 6h. This is the outage case, so page well before TTL (72h) deletes anything.
- Node free disk below 100 GB (50%), and the `disk_free_alarm` alarm.
- Disk growth that continues after the cap is reached. That points to segment-reclaim lag or other queues.