## Retention plan: `orders.dlq` on vhost `prod`

**Assumptions:** 3-node quorum queue, so every node holds a full copy. Per-message disk cost is about 2KB. I'm going from training, not live docs. Quorum-queue `message-ttl`, `max-length-bytes` and `drop-head` on 3.13 are the parts to confirm in the RabbitMQ docs.

### Math

- Peak ingest: 5,000 msg/min × 2KB = 10MB/min = 600MB/h = about **14.4GB/day per node**.
- A 6h consumer outage at peak adds about **3.6GB**. That is small, so outage tolerance doesn't drive the sizing.
- Unbounded growth fills 200GB in about 14 days of sustained peak. It would fill sooner than that, because the Raft WAL and segment files add overhead. Plan for roughly 2× the logical size on disk.
- Retention needs to cover the 6h outage plus time for a human to triage. Three days is enough.

### Config values

Use a time limit as the primary control and a size cap as a safety net:

| Setting | Value | Why |
|---|---|---|
| `message-ttl` | `259200000` (72h) | Covers the 6h outage 12× over. Worst case is 43GB logical if peak lasted 3 days. |
| `max-length-bytes` | `32212254720` (30GB) | Caps logical size at about 2 days of sustained peak. That is roughly 60GB on disk, about 30% of the node. |
| `overflow` | `drop-head` | Drops the oldest messages. Don't use `reject-publish` on a DLQ, because it would push back on the dead-lettering queues. |

```bash
# dry-run: current state
rabbitmqctl list_queues -p prod name type messages message_bytes | grep orders.dlq

# apply
rabbitmqctl set_policy -p prod --apply-to queues orders-dlq-retention \
  '^orders\.dlq$' \
  '{"message-ttl":259200000,"max-length-bytes":32212254720,"overflow":"drop-head"}'

# verify
rabbitmqctl list_policies -p prod
rabbitmqctl list_queues -p prod name effective_policy_definition | grep orders.dlq
```

Don't set `x-dead-letter-exchange` on `orders.dlq`. Expired messages should be dropped, not looped.

Disk-protection setting in `rabbitmq.conf` on each node. The default free-disk limit is only 50MB, which is far too low:

```ini
disk_free_limit.absolute = 20GB
```

### Caveats

- **Applying the policy is irreversible for the existing backlog.** Anything older than 72h, or beyond the 30GB cap, is dropped almost immediately. If those orders must be kept, first drain them with a Shovel, or with a consumer that writes to S3 or a DB, before running `set_policy`.
- **Quorum-queue TTL expiry is lazy.** Messages are removed from the head of the queue. Disk is reclaimed only after Raft log truncation, so usage can lag the policy for a while.
- **Queue arguments and policy.** If the app declares `orders.dlq` with `x-message-ttl` or `x-max-length-bytes`, the lower value wins. To enforce the caps regardless of app declarations, use `rabbitmqctl set_operator_policy` with the same definition.
- **If nothing may be lost,** this plan is wrong for you. Archive the DLQ to durable storage and keep only a short window (24h) in the queue.

### Monitoring

- **Queue depth:** alert on `rabbitmq_queue_messages{queue="orders.dlq"}` above 5M (about 10GB) or growing for more than 12h. That means consumers are down longer than expected, or messages are poisoned.
- **Disk:** alert when `rabbitmq_disk_space_available_bytes` drops below 100GB per node, well before the 20GB alarm.
- **Cap reached:** alert when `message_bytes` approaches 30GB. At that point `drop-head` is discarding messages you haven't reviewed.
- **Review** the numbers after the first real incident. If peak bursts are shorter than assumed, the 30GB cap can come down.