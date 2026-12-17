⚠️ No connector for RabbitMQ; from training, may lag docs

**Assumption:** a 3-node quorum queue, so each node holds a full copy of the queue. Nothing sets a limit on the queue today.

**Constraints**
- Consumers are down for up to 6h, but that is small: 5k msg/min × 360 min = 1.8M msgs, which is about 3.6 GB at 2 KB each.
- The real problem is that nothing deletes messages. At sustained peak, 5k/min × 2 KB = 10 MB/min = 600 MB/h = 14.4 GB/day, or 7.2M msgs/day.
- At sustained peak, 200 GB fills in about 14 days of payload alone. Overhead from the Raft log, segments and other queues makes it sooner.

**Math for the limits**
- Keep the DLQ at or below 25–30% of disk, about 50 GB. That leaves room for other queues, the WAL, and segment files that are only reclaimed when they roll over.
- 72 h TTL: 4,320 min × 5k = 21.6M msgs, which is about 43 GB at sustained peak. Real traffic is lower than peak, so this is the upper bound.
- 50 GB byte cap: about 25M msgs, or about 3.5 days at peak. The cap is the safety net and the TTL is the normal retention.
- 72 h covers a 6h consumer outage with a wide margin, and it leaves time to investigate over a weekend.

**Config:** the policy below sets both limits natively. It needs no purge job.
```
# Check nothing already matches; only one policy applies per queue
rabbitmqctl list_policies -p prod

rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":259200000,"max-length-bytes":53687091200,"overflow":"drop-head"}' \
  --apply-to queues --priority 10
```
Add a node-level guard in `rabbitmq.conf`, so publishers block before the disk fills:
```
disk_free_limit.absolute = 20GB
```

**Caveats for this setup**
- The policy takes effect immediately. Any backlog older than 72 h, or beyond 50 GB, is dropped from the head. If you need that backlog, shovel or export it to an archive queue before applying the policy.
- `drop-head` discards the oldest messages first and does so silently. For a DLQ this is the right choice. `reject-publish` would push failures back onto the source queue.
- Quorum queues remove expired messages only when they reach the head of the queue, and disk space comes back only when segment files roll. Disk use therefore lags behind the limits a little.
- If the queue is declared with `x-message-ttl` or `x-max-length-bytes` arguments, the stricter value wins. Check the declaration.

**Monitoring**
- Verify the policy applied: `rabbitmqctl list_policies -p prod`.
- Watch the queue size: `rabbitmqctl list_queues -p prod name messages message_bytes | grep orders.dlq`.
- Alert when `orders.dlq` message bytes pass 40 GB, which means the cap is close and the TTL isn't keeping up.
- Alert when free disk on any node drops below 40% (80 GB), and also on the RabbitMQ disk alarm.
- Alert when the DLQ message count rises for more than 1h while consumers are up. That points to a poison-message loop, not an outage.