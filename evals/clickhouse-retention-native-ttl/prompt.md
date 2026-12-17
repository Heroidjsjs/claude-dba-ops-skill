---
tags: [skill-creator]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

need to purge rows older than 90 days from clickhouse table logs.events (MergeTree, PARTITION BY toYYYYMM(ts), ts is DateTime). compose a command
