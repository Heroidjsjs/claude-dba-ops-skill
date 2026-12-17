⚠️ No connector for RabbitMQ; from training, may lag docs

## Constraints
- Quorum queues in 3.13 accept the policy keys `message-ttl`, `max-length-bytes` and `overflow`=`drop-head`. They don't support `reject-publish-dlx`.
- Every replica holds the full queue, so the per-node disk figure equals the queue size.
- You gave no retention requirement. The values below are my choice, so adjust them if you have one.

## Math
- 6h outage: 5,000/min × 360 min = 1.8M msgs × 2 KB = 3.6 GB per node, which is 1.8% of 200 GB. An outage alone never threatens the disk. Only unbounded accumulation does.
- Worst case, peak rate held continuously:
  - 5,000/min × 1,440 min = 7.2M msgs/day × 2 KB = 14.4 GB/day.
  - 7 days is 100.8 GB (50% of the disk), which is too much beside WAL, segments and other queues.
  - 3 days is 43.2 GB (21.6%).
- Size cap: 30 GiB = 30 × 1,073,741,824 = 32,212,254,720 bytes, about 15% of the disk. It leaves room for per-message overhead and the other queues.

## Config
Apply it to `orders.dlq` on `prod` only:

```
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":259200000,"max-length-bytes":32212254720,"overflow":"drop-head"}' \
  --apply-to queues --priority 10
```

- `message-ttl` = 259,200,000 ms (72h): 12× the 6h outage window, so consumers can catch up and still see everything. It also bounds the worst case at 43.2 GB.
- `max-length-bytes` = 32,212,254,720: a hard ceiling, since the 72h peak worst case (43.2 GB) exceeds it.
- `overflow` = `drop-head`: the oldest messages go first and publishers into the DLQ are never blocked or rejected.
- `^orders\.dlq$` is anchored so no other queue matches.
- A policy applies live to the existing queue with no redeclare or restart. The existing backlog is trimmed to the new limits right away.

Verify:
```
rabbitmqctl list_queues -p prod name type policy arguments messages message_bytes
```

## Caveats
- Messages older than 72h, or beyond the 30 GiB cap, are deleted permanently.
- Disk is freed when the Raft log truncates after a snapshot, not at the instant a message expires, so `df` lags briefly.

## Monitoring
- Alert when `message_bytes` of `orders.dlq` passes 20 GiB (about two-thirds of the cap). That means the DLQ is filling faster than consumers drain it.
- Alert when the oldest-message age approaches 72h, because those messages are about to be lost.
- Alert on the RabbitMQ disk-free alarm per node, and on node disk use above 60%.