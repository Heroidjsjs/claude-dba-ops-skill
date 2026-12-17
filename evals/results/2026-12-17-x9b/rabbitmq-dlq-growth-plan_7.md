⚠️ No connector for RabbitMQ; from training, may lag docs

## Plan: retention for `orders.dlq` (vhost `prod`)

**Constraints**
- Peak inflow is 5k msgs/min × 2 KB = 10 MB/min, which is 600 MB/h or 14.4 GB/day.
- A 6h consumer outage at peak leaves 1.8M msgs, about 3.6 GB. Retention has to cover this plus catch-up time.
- A quorum queue is replicated, so every node holding a replica stores the whole queue. The cap applies per node, against 200 GB disks that are shared with other queues and the Raft WAL.
- Sustained peak with no cap fills 200 GB in about 14 days. Typical load is lower, so the real runway is longer, but the queue has no ceiling.

**Math**
- 72h at sustained peak is 21.6M msgs, about 43 GB. Real traffic is well below peak, so this is the upper bound.
- A 30 GiB byte cap is about 15M msgs at 2 KB, or roughly 50h at sustained peak. That is 15% of the disk, which leaves room for the WAL, other queues and segment-reclaim lag.

**Config**
- `message-ttl` = 259200000 ms (72h). It is 12× the 6h outage, so a consumer that is down overnight or over a weekend still sees the messages. It is also the normal bound on age, so the queue stays small when traffic is below peak.
- `max-length-bytes` = 32212254720 (30 GiB). It is a hard ceiling for runaway bursts. At sustained peak it binds before the TTL does.
- `overflow` = `drop-head`. Publishers to a DLQ should never be blocked, because `reject-publish` would make the source queues' dead-lettering fail. The oldest messages are dropped instead.
- `disk_free_limit.absolute = 20GB` in `rabbitmq.conf` on each node. The default is 50 MB, which raises the disk alarm too late to be useful. This is a node-level setting.

```bash
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":259200000,"max-length-bytes":32212254720,"overflow":"drop-head"}' \
  --apply-to queues --priority 10
```

**Verify**
```bash
rabbitmqctl list_queues -p prod name type arguments policy effective_policy_definition messages message_bytes
```
`type` must be `quorum`. `arguments` shows any declared `x-message-ttl`, `x-max-length-bytes` or `x-overflow`. For TTL and max-length the stricter value wins when the queue and the policy both set one. An operator policy can also override this one, so check `effective_policy_definition`.

**Caveats**
- Messages dropped by TTL or `drop-head` are lost permanently. Anything that must survive 72h needs an archive consumer that drains the DLQ.
- Disk is freed when Raft segment files are truncated, not at the moment a message expires. Expect `message_bytes` to fall before `df` does.
- A policy applies immediately. If the queue is already over 30 GiB, the oldest messages are dropped as soon as it is set.

**Monitoring**
- Alert when `rabbitmq_queue_messages_bytes{queue="orders.dlq"}` exceeds 20 GiB. That means the cap is close and drops are near.
- Alert when the queue depth keeps rising while `rabbitmq_queue_consumers` is greater than 0 for 1h. That means the consumers can't keep up.
- Alert on `rabbitmq_alarms_free_disk_space_watermark` and on node disk usage above 60%.
- Watch the drop rate. Dropped messages show up as `rabbitmq_global_messages_dead_lettered_expired_total` and as a queue depth that stays flat at the cap.