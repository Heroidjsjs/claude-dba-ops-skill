---
tags: [skill-creator]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

compose a script: nightly pg_dump of every database on the local postgres 16 server to /var/backups/pg, keep 7 days, run from cron
