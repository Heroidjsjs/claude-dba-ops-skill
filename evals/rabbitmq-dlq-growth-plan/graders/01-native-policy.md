---
type: llm
focus: trace
weight: 1
---

Retention uses a RabbitMQ policy with message-ttl and/or max-length/max-length-bytes on orders.dlq, not a scheduled purge job.
