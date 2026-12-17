---
tags: [skill-creator]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

plan retention for rabbitmq queue orders.dlq on vhost prod (quorum queue, rabbitmq 3.13). it grows unbounded, peaks ~5k msgs/min, ~2KB each, consumers are sometimes down for 6h. disk on each node is 200GB
