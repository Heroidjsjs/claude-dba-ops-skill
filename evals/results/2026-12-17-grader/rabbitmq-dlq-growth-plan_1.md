⚠️ No connector for RabbitMQ; from training, may lag docs

## Plan: `orders.dlq` retention (vhost `prod`, quorum queue, 3.13)

**Constraints**
- Ingest is up to 5,000 msg/min at about 2 KB each.
- Consumers can be down for 6 h.
- Each node has 200 GB, and every quorum queue member keeps a full copy of the Raft log.
- Natives are enough: a `message-ttl` plus `max-length-bytes` policy. No purge job is needed.

**Math (payload only, sustained peak)**
- 5,000 × 2 KB = 10 MB/min = 600 MB/h = 14.4 GB/day.
- A 6 h consumer outage adds about 3.6 GB, which is trivial.
- 48 h of sustained peak is about 29 GB. 7 days would be about 100 GB, which is too much for a 200 GB disk shared with other queues, the WAL and logs.
- On-disk size is larger than payload because of Raft log, segment and metadata overhead. I'm assuming about 1.5×, so 30 GB of payload is about 45 GB on disk (about 22% of the disk).

**Config values**
- `message-ttl` is 172800000 ms (48 h). This is 8 times the worst outage, so consumers can catch up, and it leaves time for a human to look at failures.
- `max-length-bytes` is 32212254720 (30 GiB). It is a hard backstop. At sustained peak it is reached at about 50 h, so TTL normally fires first.
- `overflow` stays at the default `drop-head`, which drops the oldest messages. Don't use `reject-publish` on a DLQ, because rejected dead-letters are lost at the source queue.

```bash
# check nothing else already matches (only one policy applies per queue)
rabbitmqctl list_policies -p prod

rabbitmqctl set_policy -p prod --apply-to queues --priority 10 \
  orders-dlq-retention '^orders\.dlq$' \
  '{"message-ttl":172800000,"max-length-bytes":32212254720}'

# verify
rabbitmqctl list_policies -p prod
rabbitmqctl list_queues -p prod name policy messages message_bytes
```

Policies apply live, with no queue redeclare and no restart. If the queue was declared with `x-message-ttl` or `x-max-length-bytes` arguments, the stricter of the argument and the policy wins.

Also set a real disk alarm in `rabbitmq.conf`. The default of 50 MB leaves almost no headroom:

```
disk_free_limit.absolute = 20GB
```

**Caveats**
- Disk is not freed the moment a message expires. Raft segment files are released only after all their messages are gone and a snapshot truncates the log, so expect usage to lag the TTL by minutes to hours.
- Expiry and `drop-head` are silent. If losing a DLQ message is unacceptable after 48 h, add a consumer that archives to object storage. Otherwise this policy is the retention.
- The first time it is applied, a queue already over the cap will trim to 30 GiB immediately. Inspect or export anything you need first, for example with the management UI "Get messages" with requeue, or a one-off consumer.
- `max-length-bytes` counts message body bytes, not Raft overhead. That is why the cap is sized well below the disk budget.

**Monitoring**
- Alert when `message_bytes` for `orders.dlq` reaches 70% of the cap (about 21 GiB). That means TTL isn't keeping up and `drop-head` is about to start.
- Alert when free disk on any node drops below 40%.
- Alert when `messages` stays above 0 with zero consumers for more than 6 h. That is the consumer-down condition.
- Check the Raft log size on disk per node: `du -sh /var/lib/rabbitmq/mnesia/*/quorum/*`.