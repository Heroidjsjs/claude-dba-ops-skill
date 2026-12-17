⚠️ No connector for RabbitMQ; from training, may lag docs

**Constraints**
- Quorum queue members each hold the full queue, so the 200 GB disk on every node is the budget for one copy of the data.
- The longest known consumer outage is 6 h, so retention has to be well beyond that.

**Math**
- Peak rate: 5,000 msgs/min × 2 KB = 10 MB/min = 600 MB/h.
- Worst outage: 5,000/min × 360 min = 1.8M msgs × 2 KB = 3.6 GB.
- Unbounded at sustained peak: 200 GB ÷ 10 MB/min = 20,000 min ≈ 13.9 days until the disk fills.
- 48 h TTL at sustained peak: 10 MB/min × 2,880 min = 28.8 GB.
- 40 GB cap: 40 GB ÷ 3.6 GB ≈ 11 outages of 6 h, and 20% of the disk. The rest is left for the Raft WAL and segment overhead, other queues, and the disk alarm.

**Config**
```
rabbitmqctl set_policy -p prod --apply-to queues --priority 10 orders-dlq-retention '^orders\.dlq$' '{"message-ttl":172800000,"max-length-bytes":40000000000,"overflow":"drop-head"}'
```
- `message-ttl` = 172,800,000 ms (48 h): 8× the worst outage, so a consumer that comes back still gets everything, and the age-based bound holds at normal rates. At sustained peak it comes to 28.8 GB, under the cap.
- `max-length-bytes` = 40,000,000,000: a hard size bound that holds even if the rate stays at peak past the TTL window.
- `overflow` = `drop-head`: the oldest messages go first and publishers to the DLQ are never blocked, so dead-lettering from `orders` keeps working.
- `^orders\.dlq$`: the anchors and escaped dot match only this queue.
- Policies apply to queues dynamically, so no redeclare is needed. Policy keys have no `x-` prefix.
- Add `disk_free_limit.absolute = 20GB` to `rabbitmq.conf` on each node. That is 10% of the disk, so publishers get blocked while there is still room left.

**Verify**
```
rabbitmqctl list_queues -p prod name type messages message_bytes consumers policy effective_policy_definition | grep orders.dlq
```

**Caveats**
- Messages older than 48 h, or beyond the 40 GB cap, are lost for good. Anything you need to keep longer must be replayed or exported before then.

**Monitoring**
- Alert when `message_bytes` for `orders.dlq` passes 20 GB (50% of the cap). That means the DLQ rate is abnormal, and dropping starts at 40 GB.
- Alert when `consumers` = 0 for more than 4 h. That leaves 44 h of TTL headroom to bring consumers back.
- Alert on free disk per node below 60 GB, i.e. 30% of 200 GB, well above the 20 GB alarm limit.
- Track the DLQ ingest rate. A sustained rate of 5,000/min or more is the real problem to fix upstream.