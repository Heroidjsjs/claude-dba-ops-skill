⚠️ No connector for RabbitMQ; from training, may lag docs

**Constraints**
- Peak inflow: 5,000 msg/min × 2 KB = 10 MB/min = 600 MB/h = 14.4 GB/day, which is 7.2M msgs/day.
- Worst consumer outage of 6 h adds 1.8M msgs, or 3.6 GB. That is small next to the disk, so the outage doesn't set retention. The unbounded growth does.
- A quorum queue keeps a full copy on every member, so each node holds the whole queue. I assumed 3 members, with the queue size counted once per node.
- Quorum queues in 3.13 support `message-ttl` and `max-length-bytes` through policy. Overflow is `drop-head` by default, which drops the oldest messages.

**Math**
- 48 h at sustained peak: 14.4M msgs, about 29 GB of bodies.
- A 50 GiB cap is about 25M msgs at 2 KB, or about 83 h at sustained peak. It is a backstop that should rarely fire.
- Per node, 50 GiB plus Raft log, WAL and segment overhead (my estimate: up to about 1.5×, so about 75 GB) is roughly 35–40% of 200 GB. That leaves room for other queues and for segment-reclaim lag.

**Config**
```
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":172800000,"max-length-bytes":53687091200}' \
  --apply-to queues --priority 10
```
- `message-ttl` is 172,800,000 ms (48 h). That is 8× the longest consumer outage, so a consumer that comes back still finds everything it missed. It also gives time to investigate and replay after a weekend.
- `max-length-bytes` is 53,687,091,200 (50 GiB). It bounds the queue even if inflow exceeds the peak, so a poison-message storm can't fill the disks.
- Keep the default `overflow: drop-head`. When the cap is hit, the oldest dead letters are dropped and the newest are kept. `reject-publish` would make the source queues drop or nack the dead-lettered messages instead.
- Set `disk_free_limit.absolute = 20GB` in `rabbitmq.conf` on every node. The broker then blocks publishers before the disk is actually full. This needs a rolling restart.

**Dry run, before applying**

Check what exists and what is already set. The columns show any queue-declared `x-` args or another policy that would override or combine with this one:
```
rabbitmqctl list_queues -p prod name messages message_bytes members arguments policy effective_policy_definition --formatter pretty | grep -E 'name|orders.dlq'
rabbitmqctl list_policies -p prod
```
- Applying the policy deletes every message older than 48 h at once, and this can't be undone. If any of that backlog matters, replay it or move it to another queue first.
- Run the same `list_queues` command after applying. `effective_policy_definition` should show both keys.
- If `arguments` already holds `x-message-ttl` or `x-max-length-bytes`, the stricter of the two values applies.

**Caveats**
- Messages past 48 h are lost permanently. Messages older than the 50 GiB window are also lost, and they go oldest first.
- Quorum queues expire messages only at the head of the queue. Disk is freed only when Raft segments are truncated after a snapshot, so `message_bytes` and disk usage fall with a delay after expiry.

**Monitoring**
- Alert when `message_bytes` for `orders.dlq` is above 30 GiB (60% of the cap). That means inflow is above normal, and it fires before drop-head starts discarding.
- Alert when the oldest-message age on the queue approaches 48 h. That means consumers have been down, or lagging, for a long time.
- Alert when `disk_free` on any node is below 30% (60 GB), and page below 15%.
- Alert on `messages` growing for more than 1 h while there are no consumers.