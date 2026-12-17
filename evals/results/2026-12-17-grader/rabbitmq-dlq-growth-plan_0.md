⚠️ No connector for RabbitMQ; from training, may lag docs

# Retention plan: `orders.dlq` (vhost `prod`, quorum, 3.13)

## Constraints
- Peak inflow is 5k msg/min at 2 KB each.
- Consumers can be down for 6h.
- Each node has 200 GB of disk.
- A quorum queue replicates every message to each member. With a replica on every node, each node holds the full queue.
- Nothing currently expires or caps the queue.

## Math (peak, sustained)
| Window | Messages | Size per node |
|---|---|---|
| 1 h | 300k | 0.6 GB |
| 6 h (consumer outage) | 1.8M | 3.6 GB |
| 24 h | 7.2M | 14.4 GB |
| 72 h | 21.6M | 43 GB |

Raft WAL and segment overhead adds roughly 25–30%. Raw sizes are 1.25–1.3× on disk, so 72h at peak is about 55 GB.

Sustained peak for 72h is a worst case, since the 5k/min figure is a peak and not an average.

**Disk budget:** give the DLQ at most 25% of the disk, about 50 GB. That leaves room for other queues, the WAL, and the free-space alarm.

## Recommended retention
- **TTL 72h.** This is 12× the 6h outage, so it covers a weekend or a slow incident response.
- **Hard cap of 20M messages.** This is about 40 GB of payload, or about 50 GB on disk with overhead. It binds only if inflow stays near peak for more than about 66h.
- **`overflow` is `drop-head`.** `reject-publish` would make the dead-lettering queues refuse or drop the failed messages, which is worse than losing the oldest DLQ entries.

I used `max-length` and not `max-length-bytes` because the byte limit counts message bodies only, so it understates what's on disk.

## Apply
Policies are the native route. They can be changed without recreating the queue.

1. Before applying, check how old the head message is and how big the queue is. Applying TTL expires everything older than 72h immediately, and that can't be undone.
   ```bash
   rabbitmqctl -p prod list_queues name messages message_bytes
   ```
2. If anything older than 72h may be needed, drain or shovel it to an archive first.
3. Set the policy:
   ```bash
   rabbitmqctl set_policy -p prod --apply-to queues orders-dlq-retention '^orders\.dlq$' \
     '{"message-ttl":259200000,"max-length":20000000,"overflow":"drop-head"}'
   ```
4. Verify:
   ```bash
   rabbitmqctl list_policies -p prod
   ```

## Node protection
In `rabbitmq.conf` on every node:
```ini
disk_free_limit.absolute = 20GB
```
The default is 50 MB. At that level the disk alarm fires when the disk is nearly full, and it blocks publishers cluster-wide. 20 GB gives about 30 hours of peak inflow as warning time.

## Caveats
- **Disk space is released late.** Quorum queue segment files are deleted only after all their messages are consumed or expired and the log is truncated. Disk usage trails the message count, so size alerts on disk and not just on queue depth.
- **TTL expiry happens at the head of the queue.** Every message has the same TTL, so order is preserved and expiry is effectively exact.
- **Expired and dropped messages are gone.** There is no dead-letter target for the DLQ. If you need an audit trail, have a consumer archive messages to object storage or a database.

## Monitoring
| Metric / check | Alert threshold |
|---|---|
| `rabbitmq_queue_messages{queue="orders.dlq"}` | above 10M (50% of the cap) |
| Age of the oldest message, or the count of consumers on the queue | consumers at 0 for more than 1h |
| Node free disk (`node_filesystem_avail_bytes` or `rabbitmq_disk_space_available_bytes`) | below 100 GB (50% of the disk) |
| `rabbitmq_alarms_free_disk_space_watermark` | any firing |

The consumer-down alert at 1h gives you time to react well before the 6h case that you already see.

If the DLQ stays above the 10M-message alert for days, the cause is upstream. Retention only bounds the damage, so fix whatever is dead-lettering 5k messages a minute.