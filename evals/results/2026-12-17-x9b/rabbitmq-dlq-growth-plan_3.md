⚠️ No connector for RabbitMQ; from training, may lag docs

**Constraints**
- Quorum queue on 3.13 supports the policy keys `message-ttl`, `max-length-bytes` and `overflow` (`drop-head` or `reject-publish`). A native policy is enough, so no purge job is needed.
- Quorum queues replicate to every member, so each node holds a full copy of the queue.
- Retention has to cover the 6h consumer outage with margin. It also has to leave time to drain the backlog and to inspect failures.

**Math**
- Peak rate: 5,000 msg/min × 2 KB = 10 MB/min = 600 MB/h = 14.4 GB/day.
- A 6h outage at peak is 1.8M msgs, or about 3.6 GB per node (1.8% of 200 GB).
- Unbounded growth at a sustained peak fills the disk in about 333h (about 14 days). Peak is not sustained, so the real time is longer, but there is no ceiling.
- 72h of TTL at peak is 216M... no: 5k × 60 × 72 = 21.6M msgs, or about 43 GB (22% of the disk).
- A 50 GiB byte cap is about 25M msgs of 2 KB, or about 69h at peak. It is slightly above the TTL volume, so TTL is the normal limiter and the cap is only a backstop.

**Config values**
- `message-ttl` = `259200000` (72h). It is 12× the worst outage, so the backlog can drain and failures can be inspected before expiry.
- `max-length-bytes` = `53687091200` (50 GiB, 25% of the disk). This leaves room for Raft WAL and segment overhead, which is not counted in body bytes, and for other queues and logs.
- `overflow` = `drop-head`. The oldest DLQ messages are dropped when the cap is hit. `reject-publish` would push back on the dead-lettering source queues, so it is the wrong choice for a DLQ.
- `disk_free_limit.absolute = 20GB` in `rabbitmq.conf`. The default is 50 MB, which blocks publishers too late. 20 GB raises the alarm well before the disk is full.

```bash
rabbitmqctl set_policy -p prod --apply-to queues --priority 10 orders-dlq-retention '^orders\.dlq$' '{"message-ttl":259200000,"max-length-bytes":53687091200,"overflow":"drop-head"}'
```

**Verify.** Run this on any node. The `policy` and `arguments` columns show whether another policy or a declared `x-` argument overrides these values:
```bash
rabbitmqctl list_queues -p prod name type policy arguments messages message_bytes
```

**Caveats**
- Messages older than 72h, or beyond 50 GiB, are lost permanently. This is intended.
- A quorum queue frees disk only when whole Raft segment files hold no live messages. Disk usage lags message expiry, and that is why the cap is only 25% of the disk.
- Only one policy applies to a queue. The highest priority wins, and the policy is not merged with others.

**Monitoring**
- Alert on `rabbitmq_queue_messages{queue="orders.dlq"}` above 1.8M. That means consumers have been down for more than about 6h at peak.
- Alert on `message_bytes` above 40 GB. It is approaching the cap and messages will soon be dropped.
- Alert on node `disk_free` below 100 GB, and on any `disk_free` alarm.
- Alert on DLQ ingress rate staying above 5k/min for 30 min or more, because that points to an upstream failure rather than a consumer outage.