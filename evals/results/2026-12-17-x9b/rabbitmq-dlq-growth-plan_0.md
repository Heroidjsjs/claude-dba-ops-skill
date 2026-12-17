## Retention plan: `orders.dlq` (vhost `prod`, quorum queue, RabbitMQ 3.13)

This comes from training, not a docs lookup. The `message-ttl` and `max-length-bytes` policy keys are standard for quorum queues, but I didn't check the 3.13 docs.

**Constraints**
- Peak ingest is 5,000 msg/min × 2 KB = 10 MB/min = 600 MB/h = 14.4 GB/day.
- The worst outage is 6 h: 1.8M msgs, about 3.6 GB. That is under 2% of a 200 GB disk, so the outage isn't what fills it. The cause is that nothing ever expires.
- Quorum queues replicate to every member. Each node holds a full copy of the queue (I assumed 3 replicas), so the per-node math equals the queue total.
- Raft WAL and segment overhead plus lazy segment cleanup mean real disk use runs above the body bytes. I planned for 2× headroom.

**Math**

| Window | Messages | Body bytes (peak) |
|---|---|---|
| 6 h (outage) | 1.8M | 3.6 GB |
| 48 h | 14.4M | 28.8 GB |
| 40 GB cap | about 20M | about 66 h at sustained peak |

At 48 h of sustained peak, the queue plus overhead takes about 60 GB, roughly 30% of the disk. That leaves room for other queues, the WAL and the disk-alarm margin.

**Config values**
- `message-ttl` = `172800000` ms (48 h). This is 8× the longest observed outage. Consumers have 2 days to catch up and replay after an incident, and a sustained peak can't fill the disk.
- `max-length-bytes` = `40000000000` (40 GB). This is a backstop for abnormal bursts. Under normal peak, the TTL is the limit that applies, and the byte cap only applies if inflow exceeds the peak figure.
- `overflow` is left at the default `drop-head`. A DLQ should always accept new dead letters and discard the oldest. `reject-publish` would instead make the source queues' dead-lettering fail.
- Set these as a policy, not as queue arguments. Queue arguments are immutable after declaration, but a policy can be changed live without redeclaring the queue.

```bash
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":172800000,"max-length-bytes":40000000000}' \
  --apply-to queues --priority 10
```

Verify that the policy applies and that no declared `x-` arguments override it:

```bash
rabbitmqctl list_queues -p prod name type arguments policy effective_policy_definition messages message_bytes consumers --formatter pretty | grep -E 'name|orders.dlq'
```

`arguments` must be empty. If it shows `x-message-ttl` or `x-max-length-bytes`, the queue-level value and the policy value are both applied and the stricter one wins.

**Caveats**
- Messages older than 48 h, and the oldest messages once the queue passes 40 GB, are permanently deleted. If `orders.dlq` has no `dead-letter-exchange`, nothing keeps a copy. If you must keep them, archive before expiry. That is a different mechanism from this retention policy.
- Disk is freed when Raft segments are cleaned up, not the moment messages expire. Expect `message_bytes` to drop before the on-disk size does.
- A policy applies per vhost and queue name. If another policy with a higher priority matches `orders.dlq`, it replaces this one entirely. Only one policy applies to a queue, and policies don't merge.

**Monitoring**
- `messages` above 2M on this queue means more than the 6 h outage window has accumulated. Alert on it.
- `consumers` = 0 for more than 1 h. Alert so the 48 h clock doesn't run unnoticed.
- `message_bytes` above 30 GB means TTL is no longer the limit and the byte cap is about to be. Alert on it.
- Disk used above 60% on any node. The default free-space alarm blocks all publishers cluster-wide, so alert well before it.