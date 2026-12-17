⚠️ No connector for RabbitMQ; from training, may lag docs

Assumption: 3-node cluster, quorum queue with 3 replicas, so each node holds a full copy of the queue.

**Constraints**
- Peak inflow is 5,000 msg/min × 2 KB = 10 MB/min, which is 600 MB/h or 14.4 GB/day.
- A 6 h consumer outage adds 1.8M msgs, about 3.6 GB per node. That is 1.8% of the 200 GB disk, so outages alone are not what fills it.
- Growth is unbounded because nothing expires or trims the queue. At sustained peak, one node would fill in about 14 days. The real limit comes sooner, because the disk-free alarm blocks publishers across the whole cluster.

**Math**
- 72 h at sustained peak is 1.08 GB/h × 72, about 43 GB, or 21.6M msgs.
- The 50 GiB byte cap is 53,687,091,200 B ÷ 2 KB, about 26M msgs. That is roughly 86 h at peak, so TTL normally trims first and the cap is a backstop.
- On-disk footprint is the live data plus WAL and segment overhead. Estimate 1.3–1.5× of 50 GiB, so about 65–75 GB per node. That is about 35% of 200 GB, leaving room for other queues and the alarm threshold.
- The 6 h outage backlog is about 3.6 GB, roughly 7% of the cap, so an outage never triggers drop-head.

**Config**
```
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":259200000,"max-length-bytes":53687091200,"overflow":"drop-head"}' \
  --apply-to queues --priority 10
```
- `message-ttl` of 259200000 ms (72 h) gives 12× the longest outage and enough time to triage after a weekend. Expiry is the normal retention mechanism.
- `max-length-bytes` of 50 GiB is a hard disk ceiling for abnormal spikes, such as a poison-message storm that exceeds 5k/min.
- `overflow: drop-head` drops the oldest messages instead of blocking publishers. Quorum queues in 3.13 support `drop-head` and `reject-publish`. Blocking would push DLQ backpressure onto the `orders` queues, so `reject-publish` is the wrong choice for a DLQ.
- Policy changes apply to the existing queue immediately and need no redeploy.
- In `rabbitmq.conf`, set `disk_free_limit.absolute = 20GB`. The default is 50 MB, so the alarm would fire only when the disk is almost full. At 20 GB the alarm fires while there is still room to recover.

**Caveats**
- Messages dropped by TTL or `drop-head` are deleted permanently. `orders.dlq` has no dead-letter target of its own, and the policy sets none.
- Quorum queues release disk only when WAL and segment files are truncated, so `df` lags behind queue length for a while after expiry.

**Verify**
```
rabbitmqctl list_queues -p prod name type policy operator_policy arguments messages message_bytes consumers | grep orders.dlq
rabbitmqctl list_policies -p prod
```
The `policy` column should show `orders-dlq-retention`. The `operator_policy` and `arguments` columns show any competing operator policy or declared `x-message-ttl`/`x-max-length-bytes`, which can override these values.

**Monitoring**
- Queue `message_bytes` above 30 GB (60% of cap) means a sustained surge or a stuck producer. Page on it.
- Queue `consumers` equal to 0 for more than 1 h means the consumers are down. Alert at 1 h, well before the 6 h outage figure.
- Node free disk below 80 GB, via `rabbitmq_disk_space_available_bytes` in the Prometheus plugin or `rabbitmq-diagnostics check_local_alarms`, means the disk is nearly full.
- Queue length growing for more than 24 h while consumers are up means messages are failing again as they are replayed.