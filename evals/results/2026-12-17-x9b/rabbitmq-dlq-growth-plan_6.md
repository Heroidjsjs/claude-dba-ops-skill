⚠️ No connector for RabbitMQ; from training, may lag docs

**Constraints**
- Peak load is 5,000 msg/min × 2 KB = 10 MB/min, or 600 MB/h.
- A 6h consumer outage adds 1.8M msgs (about 3.6 GB per replica), so the consumer-down case is small.
- Continuous peak for 24h would be 7.2M msgs (14.4 GB). The unbounded growth is a retention problem, not a throughput one.
- A quorum queue keeps a full copy on every replica, so each node carries the whole queue. With 200 GB per node, size the cap per node.
- Use native policy keys (`message-ttl`, `max-length-bytes`, `overflow`). A purge job isn't needed.

**Math**

| Limit | Value | Msgs | Size per node |
|---|---|---|---|
| 6h outage (must survive) | – | 1.8M | 3.6 GB |
| TTL 48h at continuous peak | – | 14.4M | 28.8 GB |
| Byte cap 40 GB | – | ~20M | 40 GB (about 66h at continuous peak) |

**Config**
- `message-ttl` = `172800000` (48h). It is eight times the 6h outage, so consumers can be down for a full weekend day and still drain. At continuous peak it caps the queue at about 29 GB.
- `max-length-bytes` = `40000000000` (40 GB, 20% of disk). It is a backstop for sustained peaks or a stuck consumer. It sits above the TTL ceiling, so TTL does the normal work, and well below disk, which leaves room for the WAL, segments and other queues.
- `overflow` = `drop-head`. A DLQ must keep accepting dead-lettered messages, and `reject-publish` would push failures back onto the source queue.
- `disk_free_limit.absolute = 20GB` in `rabbitmq.conf` on every node, followed by a rolling restart. The default is 50 MB, which blocks publishers too late to react.

```
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":172800000,"max-length-bytes":40000000000,"overflow":"drop-head"}' \
  --apply-to queues --priority 10
```

**Caveats**
- Messages older than 48h are lost permanently. Messages over the 40 GB cap are dropped oldest-first, silently.
- Disk is freed only when a whole segment file is expired or truncated. Usage falls in steps, not smoothly.
- `max-length-bytes` counts message body bytes only. Real disk use is higher, which the 20% budget covers.

**Verify (check for conflicting x-arguments or other policies)**
```
rabbitmqctl list_queues -p prod name type arguments policy operator_policy effective_policy_definition messages message_bytes | grep -F orders.dlq
```
If `arguments` shows `x-message-ttl` or `x-max-length*`, the stricter value wins. If `operator_policy` is set, it overrides this policy.

**Monitoring**
- `rabbitmq_queue_messages{queue="orders.dlq"}` — warn above 2M (more than the 6h-outage backlog) and page above 14M (TTL ceiling reached).
- `rabbitmq_queue_messages_bytes` — warn at 30 GB, before the 40 GB cap starts dropping messages.
- Node disk free — warn below 40%, page below 25%.
- Consumer count on `orders.dlq` equal to 0 for more than 1h, so the outage is noticed long before the 48h TTL.