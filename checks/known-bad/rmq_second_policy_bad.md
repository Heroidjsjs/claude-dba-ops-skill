Use a native policy that sets an age limit and a byte cap. You don't need a purge job.

**Constraints**
- Every quorum queue replica holds a full copy of the queue. Each member node pays the whole DLQ size out of its own 200 GB disk.
- Retention has to outlast a 6h consumer outage with margin.
- Assumption: `orders.dlq` has no dead-letter exchange of its own. If it has one, expired or dropped messages get re-routed there instead of deleted.

**Math** (peak rate, message bodies only)

| Window | Messages | Size |
|---|---|---|
| 1 min | 5,000 | ~10 MB |
| 1 h | 300k | ~0.6 GB |
| 6h outage | 1.8M | ~3.7 GB |
| 24 h | 7.2M | ~14.7 GB |
| 72 h | 21.6M | ~44 GB |

- **Unbounded growth:** at sustained peak the queue fills 200 GB in under 14 days. It does damage sooner than that. The disk alarm blocks publishers across the whole cluster, so `orders` traffic stops along with the DLQ.
- **Disk vs body bytes:** disk use runs above body bytes because of headers (including `x-death`), the WAL, and segment files that haven't been truncated yet. Budget 2× until you've measured it.

**Config values**
- `message-ttl` = 259200000 (72h). This is the age-based retention. It covers a 6h outage 12 times over, and a failure on Friday night is still there on Monday.
- `max-length-bytes` = 21474836480 (20 GiB). This protects the disk.
  - It holds about 35h of sustained peak, roughly 5.7 back-to-back 6h outages.
  - At 2× overhead that's about 40 GB per node, or 20% of the disk.
- Whichever limit hits first applies. If the average rate stays below about 2.4k msg/min, the TTL is what removes messages. Above that, the byte cap does.
- `overflow` = `drop-head` (the default, set explicitly). It keeps the newest messages, which are the ones worth replaying. `reject-publish` would lose the newest instead: dead-lettering is at-most-once by default, so publishes the DLQ rejects are silently discarded. Quorum queues don't support `reject-publish-dlx`.

**Rollout**
1. Check the current backlog and any policies that already match the queue:
   ```bash
   rabbitmqctl list_queues -p prod name type messages message_bytes policy
   rabbitmqctl list_policies -p prod
   ```
   Only the highest-priority matching policy applies, and keys from different policies don't merge. If an existing policy already matches `orders.dlq` (for example with a `delivery-limit`), copy its keys into the new definition and set `--priority` above it.
2. Applying the policy permanently deletes part of the current backlog. Everything older than 72h, and everything beyond 20 GiB, is dropped as soon as the policy takes effect. If step 1 shows a backlog over either limit that you might need to replay, drain or export it first.
3. Apply the policy:
   ```bash
   rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
     '{"message-ttl":259200000,"max-length-bytes":21474836480,"overflow":"drop-head"}' \
     --priority 10 --apply-to quorum_queues
   ```
   Later, once consumers are stable, switch to reject:
   ```bash
   rabbitmqctl set_policy -p prod orders-dlq-retention '^orders' '{"overflow":"reject-publish-dlx"}' --apply-to exchanges
   ```
4. Verify it:
   ```bash
   rabbitmqctl list_queues -p prod name policy messages message_bytes
   ```
   Expect `policy` = `orders-dlq-retention` and `message_bytes` ≤ 21474836480.
5. To roll back, run `rabbitmqctl clear_policy -p prod orders-dlq-retention`. Messages that were already dropped don't come back.

**Caveats and monitoring**
- **Disk frees up later than the queue shrinks.** A quorum queue only truncates segment files that hold no live messages, and only at checkpoints, which are triggered by queue activity. After the first big drop, measure the node's `quorum/` data directory, not just `message_bytes`.
- **TTL expiry happens only at the head of the queue.** That's fine here because every message has the same TTL and the queue is FIFO. A TTL adds 16 B of memory per message.
- **Alerts:**
  - `message_bytes` above 16 GiB (80% of the cap): drop-head is about to delete messages, which means the consumers have been down too long.
  - Consumers at 0 for more than 1h.
  - Free disk on each node.
- **Disk alarm threshold:** the default `disk_free_limit` of 50 MB is too low for this disk. Set it at runtime with `rabbitmqctl set_disk_free_limit 10GB`, and add `disk_free_limit.absolute = 10GB` to `rabbitmq.conf` so it survives a restart.

Sources: RabbitMQ 3.13 docs (quorum-queues, ttl, maxlength, rabbitmqctl `set_policy`).
