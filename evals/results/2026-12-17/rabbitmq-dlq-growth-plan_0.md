# Retention plan: `orders.dlq` on vhost `prod`

No docs connector was available in this session, so this comes from training. Quorum queue support for `message-ttl`, `max-length`, `max-length-bytes` and `overflow` policies is in 3.13 as I remember it. Check it against the 3.13 docs before applying.

## Constraints
- Peak is 5k msgs/min at ~2 KB each. Consumers can be down for up to 6 h.
- Each node holds a full copy of the queue, because quorum queues replicate to every member. Disk per node is 200 GB, shared with other queues, the Raft WAL and logs.

## Math
- Peak growth is 5,000 × 2 KB = 10 MB/min, which is 600 MB/h or 14.4 GB/day per node if the peak is sustained all day.
- A 6 h outage at peak adds 3.6 GB (1.8M msgs), so the 6 h requirement is small.
- Raft WAL and segment overhead is on top of the payload. I assumed roughly 1.3× and have not verified it.
- Disk budget for this queue is ≤20% of the disk, about 40 GB per node. That leaves room for the other queues, the WAL and the free-disk alarm.

## Config values
- **`message-ttl` = 72 h (259200000 ms).** This is 12× the 6 h outage window and covers a weekend. At sustained peak it would be ~43 GB, which is above budget. Real traffic is lower than peak, and the size cap below is the hard limit.
- **`max-length-bytes` = 30 GiB (32212254720).** This is the hard cap and should hold the disk budget even if the TTL doesn't. It counts message bodies only, so the 30 GiB cap plus overhead stays under the 40 GB budget.
- **`max-length` = 15,000,000 msgs.** This is about 30 GB at 2 KB each, as a second bound if message sizes change.
- **`overflow` = `drop-head`** (the default). The oldest messages are dropped first. Don't use `reject-publish` on a DLQ, because it would make dead-lettering from the source queues fail.
- `orders.dlq` must have no DLX of its own, so expired messages are discarded and not re-routed.

## Apply
1. **Check the backlog first.** The policy takes effect immediately and trims the existing backlog irreversibly.
   ```
   rabbitmqctl list_queues -p prod name messages message_bytes consumers | grep orders.dlq
   ```
   If the backlog is above 30 GiB or 15M msgs, the oldest messages are dropped on apply. To keep any of them, drain or shovel them to a archive queue before applying.
2. **Set the policy.**
   ```
   rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' '{"message-ttl":259200000,"max-length-bytes":32212254720,"max-length":15000000,"overflow":"drop-head"}' --apply-to queues --priority 10
   ```
3. **If the app declares the queue with its own `x-message-ttl` or `x-max-length`,** the smaller value wins between queue arguments and policy. To force the limits regardless, use `rabbitmqctl set_operator_policy` with the same JSON.
4. **Raise the free-disk alarm.** The default `disk_free_limit.absolute` is 50 MB, which is too low for 200 GB disks. In `rabbitmq.conf`:
   ```
   disk_free_limit.absolute = 20GB
   ```
   This needs a node restart, so do a rolling restart.
5. **Verify:** `rabbitmqctl list_policies -p prod`, then `rabbitmqctl list_queues -p prod name messages message_bytes` after a few minutes.

## Caveats and monitoring
- **Disk space is released lazily.** Quorum queues free disk only when Raft segment files roll and are compacted, so `df` lags behind the queue length after TTL or cap trimming.
- **TTL expiry is lazy too.** In quorum queues, expired messages are removed when they reach the head of the queue. Expect `messages` to fall in steps and not smoothly.
- **Alerts:**
  - `orders.dlq` `message_bytes` above 20 GiB (about 67% of the cap).
  - `consumers = 0` for more than 1 h.
  - Free disk below 30% on any node.
  - A DLQ publish rate above ~1k msgs/min sustained. The DLQ rate is the real signal, so alert on it before the cap is hit.
- **Dropped messages are lost for good.** If DLQ contents are business-critical, add a consumer that archives them to durable storage. Retention limits only bound disk use. They don't replace fixing why messages dead-letter, such as poison messages or a failing downstream.