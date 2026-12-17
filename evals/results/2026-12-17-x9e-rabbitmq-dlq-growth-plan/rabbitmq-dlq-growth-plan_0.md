⚠️ No connector for RabbitMQ; from training, may lag docs

## Constraints
- Quorum queues replicate in full, so each node holds the whole queue and 200 GB is the ceiling per node.
- The native `message-ttl`, `max-length-bytes` and `overflow` policy keys cover this, so no purge job is needed.
- Retention has to outlast the longest consumer outage (6 h), or messages expire before anyone reads them.

## Math
- Peak rate: 5,000/min × 60 = 300,000 msgs/h × 2 KB = 600 MB/h.
- 6 h outage: 5,000 × 360 = 1.8M msgs × 2 KB = 3.6 GB.
- Unbounded at sustained peak: 200 GB ÷ 0.6 GB/h ≈ 333 h ≈ 14 days until the disk alarm blocks publishers.
- TTL 24 h at sustained peak: 24 × 0.6 GB = 14.4 GB.
- Size cap: 20 GiB = 21,474,836,480 bytes ≈ 10% of the disk, which is ≈ 33 h of peak.

## Config
```
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":86400000,"max-length-bytes":21474836480,"overflow":"drop-head"}' \
  --apply-to queues
```
- `message-ttl` = 86,400,000 ms (24 h) is 4× the 6 h outage. Consumers get 18 h to catch up after recovery, and normal flow stays about 14 GB.
- `max-length-bytes` = 20 GiB is the hard backstop. It's 5.5× the 3.6 GB outage backlog, and it leaves ~90% of the disk for Raft WAL/segment overhead, other queues and the OS.
- `overflow` = `drop-head`: the oldest messages go first and publishers to the DLQ are never blocked. Dead-lettering from `orders` keeps working.
- A policy applies to the existing queue with no redeclare or restart. Policies can't change queue arguments, so don't declare these as `x-` args.

## Caveats
- Messages dropped by TTL or by the size cap are lost permanently. A dead letter older than 24 h, or beyond the newest 20 GiB, is unrecoverable.
- Disk is freed when old Raft segment files are deleted, not at the moment a message expires. Expect the usage drop to lag.

## Verify
```
rabbitmqctl list_queues -p prod name type messages message_bytes effective_policy_definition | grep orders.dlq
```
Expect type `quorum` and the three keys above.

## Monitoring
- Alert on `rabbitmq_queue_messages{queue="orders.dlq"}` above 3M. That's ≈ 10 h of peak, more than the 6 h outage, so it means consumers are failing.
- Alert on `message_bytes` above 15 GB. At that size the 20 GiB cap is about to start dropping messages.
- Alert when `consumers` has been 0 for more than 1 h.
- Alert when node disk free falls below 50 GB. The disk alarm blocks all publishers cluster-wide, and the default `disk_free_limit` (50 MB) fires far too late.