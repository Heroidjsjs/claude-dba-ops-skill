## Constraints

- A quorum queue replicates every message to each member. Assuming 3 members, each node holds a full copy, so the per-node size equals the queue size.
- Quorum queues in 3.13 support `message-ttl`, `max-length`, `max-length-bytes` and `overflow` of `drop-head` or `reject-publish`. This is from training, not looked up.
- Disk is freed only after Raft log segments are truncated, so on-disk size lags the logical size.

## Math

- Backlog during a 6h consumer outage: 5,000/min × 360 min = 1.8M msgs × 2 KB = 3.6 GB.
- Retention of 48h at peak, the TTL target: 5,000/min × 2,880 min = 14.4M msgs × 2 KB = 28.8 GB.
- Count cap at 15M msgs: 15M × 2 KB = 30 GB payload per node. That is 15% of the 200 GB disk, which leaves room for WAL, segments and metadata overhead, and other queues.

## Config

```
rabbitmqctl set_policy -p prod --apply-to quorum_queues orders-dlq-retention '^orders\.dlq$' '{"message-ttl":172800000,"max-length":15000000,"overflow":"drop-head"}'
```

- `message-ttl` = 172,800,000 ms (48h): this is 8× the 6h worst-case outage. A message that outlives an outage is still there when consumers return, and nothing older than 48h accumulates.
- `max-length` = 15,000,000: this is the hard ceiling at about 30 GB payload. It is just above the 14.4M msgs that 48h at peak produces, so it only trips on a sustained rate above the stated peak.
- `overflow` = `drop-head`: the oldest messages go first, and dead-lettering from source queues never blocks.

## Caveats

- If the cap or TTL trips, messages are discarded, because the DLQ has no dead-letter exchange of its own.
- Disk usage can stay above the logical size for a while, because space comes back only when segments are truncated.

## Verify

```
rabbitmqctl list_queues -p prod name type messages message_bytes policy effective_policy_definition
```

`type` should read `quorum`, and `policy` should read `orders-dlq-retention`.

## Monitoring

- Alert on `rabbitmq_queue_messages{queue="orders.dlq"}` above 10M. That is about 70% of the cap and means consumers have been down far longer than 6h.
- Alert on node `disk_free` below 100 GB, which is half the disk.
- Alert on the rate of messages entering `orders.dlq`. A sustained rate above 5,000/min is a new peak and invalidates the sizing.
- Watch the disk alarm. The default `disk_free_limit.absolute` is 50 MB, so publishers block almost too late to react. Raise it, for example to `disk_free_limit.absolute = 20GB` in `rabbitmq.conf`.