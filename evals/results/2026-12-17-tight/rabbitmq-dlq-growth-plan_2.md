⚠️ No connector for RabbitMQ; from training, may lag docs

## Plan: retention for `orders.dlq` (vhost `prod`)

**Constraints**
- Quorum queue on RabbitMQ 3.13, replicated, so every replica node holds the full data set.
- Consumers can be down for 6h.
- Disk is 200GB per node.
- Peak is 5k msgs/min at ~2KB each.

**Math (peak sustained)**

| Window | Messages | Payload |
|---|---|---|
| 1 min | 5,000 | 10 MB |
| 1 h | 300k | 0.6 GB |
| 6h outage | 1.8M | ~3.6 GB |
| 24h | 7.2M | ~14.4 GB |
| 72h | 21.6M | ~43 GB |
| 7d | 50.4M | ~100 GB |

- **Overhead assumption:** the Raft log (WAL and segments) adds overhead on top of payload, so I assume ~1.5x on disk.
- **Disk budget:** at most 20% of the disk (~40GB) for this queue, since the node also holds other queues and the OS.
- **Byte cap:** 20GB of payload, which is about 30GB on disk with overhead.
  - That is about 10M messages, or ~33h at sustained peak.
  - It covers the 6h outage more than 5x over.
- **Time cap:** 72h. That is the 6h outage plus time to diagnose and replay.
  - At sustained peak, 72h (~43GB) exceeds the byte cap. The byte cap then acts as the hard disk guard.
  - At normal rates, the TTL does the trimming.

**Config**

```bash
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":259200000,"max-length-bytes":20000000000,"overflow":"drop-head"}' \
  --apply-to queues --priority 10
```

- `message-ttl` is 259,200,000 ms, which is 72h.
- `max-length-bytes` is 20GB.
- `overflow: drop-head` drops the oldest messages first.
  - I avoid `reject-publish` here. It would push back on the source queues' dead-lettering instead of shedding old DLQ data.
- The policy applies at runtime, with no queue redeclare or restart.
- Add a node-level guard in `rabbitmq.conf`: `disk_free_limit.absolute = 20GB`. The default of 50MB is too low. This blocks publishers before the disk fills.

**Caveats**
- Only one policy applies per queue. Run `rabbitmqctl list_policies -p prod` and make sure no higher-priority policy already matches `orders.dlq`.
- If the app declares the queue with `x-message-ttl` or `x-max-length-bytes`, those values can interact with the policy. Run `rabbitmqctl list_queues -p prod name arguments policy` and check.
- `drop-head` and TTL drop DLQ messages silently once the limits are hit. Anything you want to keep must be replayed or exported within 72h, or sooner under peak load.
- Disk space comes back only after Raft segment files are truncated, so it lags message removal. Don't expect an instant drop in `df`.
- `max-length-bytes` counts message body bytes, not Raft overhead. That is why I used the 1.5x margin.

**Verify and monitor**

```bash
rabbitmqctl list_policies -p prod
rabbitmqctl list_queues -p prod name type messages message_bytes policy
```

Alert on:
- `orders.dlq` message_bytes above 14GB (70% of the cap). This means drops are near.
- Ready messages growing for more than 6h, which means the consumers are down.
- Node free disk below 100GB (50%).
- The disk-free alarm firing.