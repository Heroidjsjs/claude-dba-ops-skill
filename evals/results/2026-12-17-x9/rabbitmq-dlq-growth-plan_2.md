⚠️ No connector for RabbitMQ; from training, may lag docs

## Plan: `orders.dlq` retention (vhost `prod`, quorum queue, 3.13)

**Constraints**
- Peak is 5k msg/min at about 2 KB per message. Consumers can be down for 6 h.
- Each node has 200 GB of disk.
- A quorum queue keeps a full copy on every replica, so each member node holds the whole queue.
- If a node hits `disk_free_limit`, the disk alarm blocks publishers cluster-wide. That makes unbounded DLQ growth a production outage risk.

**Math (at sustained peak, which is an upper bound)**

| Window | Messages | Size per node |
|---|---|---|
| 1 h | 300k | 0.6 GB |
| 6 h (the outage you must absorb) | 1.8M | 3.6 GB |
| 24 h | 7.2M | 14.4 GB |
| 72 h | 21.6M | 43.2 GB |
| Unbounded | n/a | fills 200 GB in about 14 days |

**Retention choice**
- Keep 72 h of messages. That is 12× the 6 h outage, so consumers can be down for days and still lose nothing.
- Put a byte cap behind the TTL at 40 GB, which is 20% of the disk. At sustained peak that is about 66 h of data.
- Quorum queues also use disk for the Raft WAL and segment files, and `max-length-bytes` counts only message bodies. Treat the real footprint as roughly 1.3× the cap, or about 52 GB. That is still about 26% of the disk.
- Overflow stays `drop-head`, which drops the oldest messages first. `reject-publish` would make the source queues' dead-lettering fail, so don't use it on a DLQ.

**Config**

First, do a dry run. Check the current size before applying, because the policy deletes any backlog older than 72 h or beyond 40 GB right away. If you need that backlog, drain or shovel it elsewhere first.
```
rabbitmqctl -p prod list_queues name messages message_bytes consumers | grep orders.dlq
```

Apply the policy:
```
rabbitmqctl -p prod set_policy --apply-to queues --priority 10 \
  orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":259200000,"max-length-bytes":40000000000,"overflow":"drop-head"}'
```

Verify it:
```
rabbitmqctl -p prod list_policies
rabbitmqctl -p prod list_queues name policy effective_policy_definition | grep orders.dlq
```

Also raise the disk alarm in `rabbitmq.conf` on every node. The default of 50 MB is far too low to react in time:
```
disk_free_limit.absolute = 50GB
```

**Caveats for this setup**
- A policy is the right tool because it changes without redeclaring the queue. If the app declares `orders.dlq` with its own `x-message-ttl` or `x-max-length-bytes`, the smaller value of each wins.
- Quorum queues reclaim disk only when segment files roll and the log is truncated. Disk usage can lag behind the queue length after a drop, so don't expect an immediate drop in `df`.
- TTL expiry is lazy. Expired messages are removed when they reach the head of the queue, which suits a FIFO DLQ.
- The cap silently discards the oldest messages. If you need them long-term, archive them from the DLQ with a consumer or Shovel before they age out.

**Monitoring**
- Run `rabbitmqctl -p prod list_queues name messages message_bytes` on a schedule. Alert when `message_bytes` is above 30 GB (75% of the cap) or `messages` is above 15M.
- Alert on free disk on each node below 30% (60 GB). Also alert on any `disk_free_alarm`, which shows in `rabbitmq-diagnostics alarms`.
- A DLQ that is growing while its consumer count is 0 for more than 1 h means the consumers are down. That alert matters more than the size alerts.