⚠️ No connector for RabbitMQ; from training, may lag docs

**Constraints**
- Quorum queue, RabbitMQ 3.13, vhost `prod`, 200 GB disk per node.
- Every node that hosts a replica stores a full copy of the queue. A 3-node queue uses the same bytes on each of the 3 nodes.
- The consumer outage window is 6 h. Retention must be well past that, so messages survive an outage and can be reprocessed.

**Math (peak 5k msg/min, 2 KB each)**
- Rate: 5,000 × 2 KB = 10 MB/min = 600 MB/h = 14.4 GB/day.
- One 6 h outage: 1.8M msgs ≈ 3.6 GB.
- 200 GB at sustained peak fills in about 14 days. This is the current unbounded failure mode.
- Chosen TTL of 72 h at sustained peak: 21.6M msgs ≈ 43 GB of payload. Real use is lower because peak isn't constant.
- Raft log, WAL and segment overhead: budget about 1.5×, so about 65 GB, or about 33% of the disk.
- Message count cap: 20M msgs ≈ 40 GB of payload (`max-length-bytes` counts bodies only).

**Config**
One policy handles both time and size limits. No purge job is needed.

```
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":259200000,"max-length":20000000,"max-length-bytes":42949672960,"overflow":"drop-head"}' \
  --apply-to queues --priority 10
```

- `message-ttl`: 72 h, which is 12× the outage window. Lower it if you don't need 3 days to inspect or replay.
- `max-length` and `max-length-bytes`: a hard backstop of 20M msgs or 40 GiB, whichever is hit first. It protects the disk if the DLQ gets a flood.
- `overflow: drop-head`: the oldest messages are dropped when a limit is hit. Quorum queues support only `drop-head` and `reject-publish`. `reject-publish` would make the source queues' dead-lettering fail and back up the order flow, so it is the wrong choice for a DLQ.
- Add a free-space safety net in `rabbitmq.conf`: `disk_free_limit.absolute = 20GB`. The default of 50 MB blocks publishers too late.

**Caveats for this setup**
- Quorum queues in 3.13 support queue-level TTL only, not per-message TTL. That is why the policy uses `message-ttl`.
- Expired messages are removed from the head of the queue. Disk is reclaimed only after Raft segment files are fully truncated, so disk usage lags the TTL by some time. Don't expect an instant drop after applying the policy.
- If `orders.dlq` was declared with its own `x-message-ttl` or `x-max-length` arguments, the queue arguments and the policy are merged. The smaller value wins. Check with `rabbitmqctl list_queues -p prod name arguments policy`.
- The existing backlog is trimmed once the policy applies. Anything older than 72 h or beyond the caps is lost, so export first if you need it (for example with the shovel plugin to an archive queue).

**Monitoring**
- Queue size: `rabbitmqctl list_queues -p prod name messages message_bytes | grep orders.dlq`
- Alert on:
  - `rabbitmq_queue_messages{queue="orders.dlq"}` above 10M (50% of the cap), meaning the DLQ is filling faster than TTL drains it.
  - Node disk usage above 60%.
  - Any `disk_free` alarm.
  - Messages being dropped at the cap. This shows as the queue sitting at `max-length` while TTL expiry is lagging.
- Alert separately on consumer count = 0 for more than 1 h, so the 6 h outages are caught early.