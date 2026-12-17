⚠️ No connector for RabbitMQ; from training, may lag docs

## Plan: `orders.dlq` retention (vhost `prod`, quorum, 3.13)

**Constraints**
- The queue is unbounded and every quorum member holds a full copy, so each node's 200GB disk fills with this one queue.
- The retention window must cover a 6h consumer outage with margin, and leave room for the other queues.

**Math** (peak rate 5k msg/min × 2KB = 10MB/min = 600MB/h)
- A 6h outage at peak is about 3.6GB (1.8M messages).
- With unbounded growth at sustained peak, the disk fills in about 14 days (200GB ÷ 10MB/min). That is the worst case, with no per-message overhead, WAL or segment slack counted.
- A 72h TTL at sustained peak holds about 43GB of bodies, or roughly 55–60GB on disk with overhead. That is about 30% of the disk.
- A byte cap of 40GB (`max-length-bytes`) is a backstop. It counts body bytes only, so budget about 25–30% more on disk.
- 72h is 12× the longest outage you've seen, so a consumer fix can wait over a weekend without losing messages.

**Config:** use a policy, not a purge job.

```bash
# Check first: existing backlog and any policy that already matches
rabbitmqctl -p prod list_queues name type messages message_bytes
rabbitmqctl -p prod list_policies

# Apply
rabbitmqctl -p prod set_policy --apply-to queues --priority 10 \
  dlq-retention '^orders\.dlq$' \
  '{"message-ttl":259200000,"max-length-bytes":42949672960,"overflow":"drop-head"}'
```

- `message-ttl` is 72h in ms.
- `max-length-bytes` is 40GiB.
- `overflow: drop-head` drops the oldest messages first, and it is the default for quorum queues.
- Don't use `reject-publish` here. The source queue's at-most-once dead-lettering would drop the rejected message anyway, so it gains nothing.
- `--priority 10` stops a lower-priority policy from overriding these keys. Only one policy applies to a queue, so check `list_policies` for a broader match like `.*dlq.*`.

**Caveats**
- **The policy trims immediately and irreversibly.** If the queue already holds more than 40GiB or messages older than 72h, they are deleted on apply. Check `message_bytes` and the oldest message age first, and export anything you need to keep. Alternatively, start with a looser TTL and tighten it in steps.
- Quorum queues expire messages only at the head, and disk space comes back only when Raft log segments are truncated. Expect free space to lag the drops by minutes to hours.
- Set a disk alarm margin that fires before the disk fills. The default `disk_free_limit` is 50MB, which is too low. Use `disk_free_limit.absolute = 20GB` in `rabbitmq.conf`.

**Monitoring**
- Alert on `rabbitmq_queue_messages{queue="orders.dlq"}` or queue bytes above 50% of the cap (20GiB). Page at 80%.
- Alert on consumer count = 0 for more than 1h, because that is when the DLQ starts growing.
- Alert on node disk free below 40%.
- Watch for drops. Messages lost to TTL or `drop-head` aren't logged by default. If you need to know, add a DLX on `orders.dlq` that routes to a small archive queue, or consume and archive to object storage.