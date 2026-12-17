⚠️ No connector for RabbitMQ; from training, may lag docs

**Constraints**
- Quorum queues replicate to every member, so each node holds a full copy of the queue. Budget disk per node.
- The queue has no TTL or length limit, so the only bound is the 200 GB disk. A full disk triggers the disk alarm and blocks publishers on the whole cluster, not just this queue.
- The retention window must be longer than the 6h consumer outage, so a normal outage never loses messages.

**Math**
- Peak rate: 5,000 msgs/min × 60 = 300,000 msgs/h × 2 KB = 600 MB/h.
- Worst consumer outage: 5,000 × 360 min = 1.8M msgs × 2 KB = 3.6 GB.
- Retention at 24h of sustained peak: 300,000 × 24 = 7.2M msgs × 2 KB = 14.4 GB.
- Raft log, WAL and segment overhead, assuming about 2× payload: 14.4 GB × 2 = 28.8 GB, or 14% of 200 GB.
- Byte cap: 20 GB payload × 2 = 40 GB, or 20% of 200 GB. That leaves 160 GB for the other queues, the WAL and the disk-free limit.

**Config**

| Key | Value | Reason |
|---|---|---|
| `message-ttl` | `86400000` (24h) | It is 4× the 6h outage, so consumers can be down for hours and still drain everything. At peak it holds 14.4 GB. |
| `max-length-bytes` | `20000000000` (20 GB) | Hard disk ceiling if the rate exceeds the peak figure. 20 GB × 2 overhead = 40 GB per node. |
| `overflow` | `drop-head` | The oldest messages go first. This is the default for quorum queues, and the cap never blocks publishers. |

```
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' '{"message-ttl":86400000,"max-length-bytes":20000000000,"overflow":"drop-head"}' --apply-to queues --priority 10
```

Also set `disk_free_limit.absolute = 20GB` in `rabbitmq.conf`. The 50 MB default is far too low for 200 GB disks. The alarm then fires with 20 GB still free, before the disk fills.

**Verify**
```
rabbitmqctl list_policies -p prod
rabbitmqctl list_queues -p prod name type messages message_bytes policy arguments
```
`policy` should show `orders-dlq-retention`, and `messages` and `message_bytes` should settle below the caps.

**Caveats**
- Messages older than 24h, or beyond the 20 GB cap, are deleted permanently. Nothing sits behind this DLQ.
- Quorum queues free disk when Raft log segments roll and are truncated, not per message. `message_bytes` can fall before `df` does, so expect a lag of minutes after the policy applies.

**Monitoring**
- Alert when `rabbitmq_queue_messages_bytes{queue="orders.dlq"}` goes above 10 GB. That is half the cap, and it means the consumers are down or too slow.
- Alert on a sustained rise in `rabbitmq_queue_messages` with zero consumer acks. This catches an outage well before the 24h TTL is reached.
- Alert on node disk free below 60 GB, to leave room before the 20 GB `disk_free_limit` blocks publishers.
- Watch for `drop-head` activity: if `message_bytes` stays pinned at about 20 GB, the cap is dropping messages and the consumers need fixing.