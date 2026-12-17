**Constraints**
- The DLQ only needs to hold the backlog from a 6h consumer outage plus time to investigate. Everything older is disposable.
- Each node holds a full copy of the queue, because quorum queue replicas replicate the whole Raft log. The cap therefore has to fit within 200 GB per node, together with the other queues' data and the WAL.

**Math**
- Rate: 5,000 msgs/min × 60 = 300,000 msgs/h × 2 KB = 600 MB/h.
- 6h outage: 5,000 × 360 = 1.8M msgs × 2 KB = 3.6 GB.
- 72h at constant peak: 5,000 × 4,320 min = 21.6M msgs × 2 KB = 43.2 GB. This is a ceiling, since peak isn't sustained.
- Size cap: 40 GB = 40,000,000,000 bytes, which is 20% of the 200 GB disk.
- Raft log overhead and lagging segment truncation could push real disk use to about 1.5–2× the cap. That is 60–80 GB, or at most 40% of the disk.

**Config**

One policy on the vhost, with no consumer or app changes:

```bash
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":259200000,"max-length-bytes":40000000000,"overflow":"drop-head"}' \
  --apply-to queues
```

- `message-ttl` = 259,200,000 ms (72h). This is 12× the 6h outage window, so a backlog from an outage is never expired before consumers return. It also leaves 3 days to inspect failures.
- `max-length-bytes` = 40 GB. This is the hard disk bound when inflow exceeds the peak you measured. It is 11× the 6h backlog, so an outage never hits it.
- `overflow` = `drop-head`. When the cap is hit, the oldest messages go first and publishers to `orders.dlq` are never blocked. Quorum queues support `drop-head` and `reject-publish`.
- Also set `disk_free_limit.absolute = 20GB` in `rabbitmq.conf` on each node. The disk alarm will then block publishers at 180 GB used instead of the default 50 MB free, which leaves room for Raft segment growth.

Verify:
```bash
rabbitmqctl list_queues -p prod name type messages message_bytes consumers policy arguments
```
The `policy` column should show `orders-dlq-retention`, and `type` should show `quorum`.

**Caveats**
- Messages are lost permanently once they pass 72h or the 40 GB cap. Nothing dead-letters them onward.
- Quorum queues reclaim disk only when the Raft log truncates (segment rollover and snapshot). Disk use therefore trails the live message count after expiry and won't drop immediately.

**Monitoring**
- Alert when `rabbitmq_queue_messages_bytes{queue="orders.dlq"}` stays above 20 GB (50% of the cap). That means inflow is above the planned peak.
- Alert when the queue has 0 consumers and messages > 0 for more than 1h, so a down consumer is noticed well before the 72h TTL.
- Alert when node `disk_free` falls below 100 GB (50% used).
- Alert on any `disk_free` alarm in the management UI or `rabbitmq-diagnostics alarms`.