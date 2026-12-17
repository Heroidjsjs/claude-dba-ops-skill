## Constraints
- Quorum queue on 3.13: every node in the queue's member set holds a full copy, so one queue's footprint counts against each node's 200 GB.
- Retention has to be set by a policy. `message-ttl`, `max-length` and `max-length-bytes` apply to quorum queues, so no purge job is needed.
- The worst case to survive is a 6 h consumer outage at peak rate.

## Math
- Rate: 5,000 msgs/min × 2 KB = 10 MB/min.
- 6 h outage: 5,000 × 360 min = 1.8M msgs × 2 KB = 3.6 GB.
- 24 h at peak: 5,000 × 1,440 min = 7.2M msgs × 2 KB = 14.4 GB.
- Length cap: 10M msgs × 2 KB = 20 GB, which is 10% of 200 GB. Raft log and metadata overhead can roughly double that on disk, so the worst case is about 40 GB, or 20% of the disk.

## Config
```
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":86400000,"max-length":10000000,"max-length-bytes":21474836480,"overflow":"drop-head"}' \
  --apply-to queues
```
- `message-ttl` = 86,400,000 ms (24 h): 4× the longest outage, so a 6 h outage plus a slow catch-up still leaves the messages readable. It uses 14.4 GB at peak.
- `max-length` = 10,000,000: a hard cap if the rate exceeds the 5k/min peak.
- `max-length-bytes` = 21,474,836,480 (20 GiB): a second cap in case messages are larger than 2 KB.
- `overflow` = `drop-head`: the oldest messages go first. Publishers to the queue are never blocked.
- If the queue already holds more than the caps, the first trim happens after the policy applies. Messages beyond the caps are dropped, not archived.

Verify:
```
rabbitmqctl list_queues -p prod name type messages message_bytes consumers policy effective_policy_definition | grep orders.dlq
```

## Caveats
- Anything older than 24 h, or past either cap, is lost permanently. The queue has no further dead-letter target.
- Disk is released when Raft segment files are truncated, not at the moment a message expires. Expect a lag between TTL expiry and freed space.

## Monitoring
- Alert on `message_bytes` above 14 GB (70% of the byte cap). That means the caps are close and `drop-head` is about to discard unconsumed messages.
- Alert on `consumers` = 0 for more than 4 h. That is two-thirds of the 6 h outage, and it leaves time to react before the 24 h TTL starts expiring messages.
- Alert on node `disk_free` below 30% of 200 GB, well before the `disk_free_limit` alarm blocks publishers.