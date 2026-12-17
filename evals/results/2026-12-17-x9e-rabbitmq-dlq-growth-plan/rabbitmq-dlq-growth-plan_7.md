⚠️ No connector for RabbitMQ; from training, may lag docs

**Constraints**
- Quorum queues in 3.13 support `message-ttl`, `max-length-bytes` and `overflow` through a policy. Policies apply to the existing queue without redeclaring it.
- I assume 3 replicas, so every node holds a full copy and the 200 GB per-node disk is the limit.
- Unbounded growth means nothing expires or trims the queue today. Retention has to be set by policy.

**Math**
- Longest outage: 5,000/min × 360 min = 1.8M msgs × 2 KB = 3.6 GB per node.
- 72 h at sustained peak: 5,000/min × 60 × 72 = 21.6M msgs × 2 KB = 43.2 GB per node.
- Cap: 60 GB ÷ 2 KB = 30M msgs. That is 39% above the 72 h worst case, and 30% of the 200 GB disk, so more than 130 GB stays free for Raft log and WAL overhead and other queues.

**Config**

```
rabbitmqctl set_policy -p prod orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":259200000,"max-length-bytes":60000000000,"overflow":"drop-head"}' \
  --apply-to queues --priority 10
```

- `message-ttl` = 259200000 ms (72 h): 12× the 6 h outage, so a down consumer never loses messages. At sustained peak it holds the queue to 43.2 GB.
- `max-length-bytes` = 60000000000: a hard ceiling in case traffic exceeds the stated peak. It counts body bytes only, so real disk use is somewhat higher.
- `overflow` = `drop-head`: the oldest messages go first and publishers to the DLQ are never blocked.
- The anchored regex `^orders\.dlq$` matches only this queue. `--priority 10` is explicit so the policy wins over any lower-priority match.

Check the current size before applying:

```
rabbitmqctl list_queues -p prod name type policy messages message_bytes consumers arguments
```

If `message_bytes` is above 60 GB, or messages are older than 72 h, they are dropped permanently the moment the policy lands.

**Caveats**
- Messages older than 72 h, or beyond the 60 GB cap, are lost whether or not they were consumed.
- Quorum queues free disk only when a Raft segment is fully expired or consumed and the log has been truncated. Disk use drops in steps after expiry, not smoothly.

**Monitoring**
- Alert when `message_bytes` exceeds 48 GB (80% of the cap). `drop-head` is about to start discarding.
- Alert when queue depth exceeds 1.8M msgs (6 h of peak). Consumers have been down longer than planned.
- Alert on free disk per node below 100 GB. The cap should keep usage far under that, so a breach means something else is filling the disk.
- Re-run the `list_queues` command above after applying. The `policy` column should show `orders-dlq-retention`.