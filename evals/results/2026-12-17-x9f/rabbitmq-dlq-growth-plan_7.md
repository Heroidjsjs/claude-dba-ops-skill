⚠️ No connector for RabbitMQ; from training, may lag docs

**Constraints**
- A quorum queue replicates fully, so every member node stores the whole queue. Size against one node's 200 GB.
- Retention has to outlast the worst consumer outage (6 h) with margin, and it must be bounded so the queue can't fill the disk.

**Math**
- Peak: 5,000/min × 60 = 300,000 msgs/h.
- Worst outage: 300,000 × 6 h = 1.8M msgs × 2 KB = 3.6 GB.
- 24 h at sustained peak: 300,000 × 24 = 7.2M msgs × 2 KB = 14.4 GB, which is 7.2% of 200 GB.
- Size cap: 20 GiB = 21,474,836,480 bytes ≈ 10.7M msgs × 2 KB, about 36 h at peak.
- Quorum queues add Raft log and per-message overhead beyond the body bytes. Budget 2–3× the cap, so 40–60 GB, which is 20–30% of the disk.

**Config**

```
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":86400000,"max-length-bytes":21474836480,"overflow":"drop-head"}' \
  --apply-to queues --priority 10
```

- `message-ttl` = 86,400,000 ms (24 h): 4× the 6 h outage, so a consumer that comes back late still finds everything. It is the normal retention limit.
- `max-length-bytes` = 21,474,836,480 (20 GiB): hard ceiling above the 14.4 GB expected at 24 h. If the rate spikes past peak, the cap holds before disk does.
- `overflow` = `drop-head`: the oldest messages go first and publishers to `orders.dlq` never block.
- The `^orders\.dlq$` pattern is anchored, so the policy matches only this queue. `--priority 10` makes it win over lower-priority generic policies.

**Caveats**
- Messages past 24 h, or past the 20 GiB cap, are deleted permanently. Nothing is archived.
- `max-length-bytes` counts message body bytes only, not Raft overhead.
- Disk is freed only when whole Raft segment files are no longer needed, so usage trails the TTL and cap. Expect a lag after expiry.

**Verify**

```
rabbitmqctl list_queues -p prod name type messages message_bytes policy effective_policy_definition --formatter pretty | grep orders.dlq
```

Expect `type` = quorum, `policy` = orders-dlq-retention, and the TTL and cap in the effective definition.

**Monitoring**
- Alert when `rabbitmq_queue_messages_bytes{queue="orders.dlq"}` stays above 15 GB. That means the queue is near the cap and messages are being dropped.
- Alert when the message count stays above 7.2M. That means the TTL is no longer the limiting factor.
- Alert on node free disk below 30% (60 GB). Set `disk_free_limit.absolute = 20GB` so the broker raises its disk alarm before the disk is full.
- Alert on a consumer count of 0 on `orders.dlq` for more than 1 h. That is the early signal of the 6 h outage case.