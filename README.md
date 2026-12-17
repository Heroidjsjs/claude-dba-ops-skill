# dba-ops-runbook

A Claude skill for database and infrastructure work. Paste an error, ask for a command, or ask for a runbook, and Claude answers in the shape that fits the request.

It covers PostgreSQL, MySQL/MariaDB, MongoDB, ClickHouse, Apache Kafka, RabbitMQ, Ansible, Authentik, Linux, cron and logrotate.

## Install

**Claude Code:** clone into your personal skills folder.

```bash
git clone https://github.com/Heroidjsjs/claude-dba-ops-skill ~/.claude/skills/dba-ops-runbook
```

To use it in one project only, clone into `.claude/skills/dba-ops-runbook/` in that project.

**Claude.ai:** upload `SKILL.md` as a skill.

## What you get

| You ask | You get |
|---|---|
| "check if X is up" | One probe command, nothing else |
| "compose a command" or "compose a script" | Short, ready-to-run code with terse comments |
| "write a runbook" or "how to enable X" | Step-by-step guide with verification |
| Sizing, migration or retention questions | A plan with the math and config values |
| "explain X" | A plain explanation, one probe, and what to do with its output |

## How it answers

- **Built-in features first.** For example, a ClickHouse `TTL` instead of a cron job that runs `DELETE`.
- **Safety steps are never dropped.** Dry runs, backups before irreversible changes, and atomic writes stay in even the shortest answer.
- **Checked against official docs.** Claude looks up flags and settings through MCP connectors (context7, deepwiki, ClickHouse docs). Without a connector, version-specific answers carry a warning.

## Testing

`evals/` holds the test cases. `checks/` runs each answer for real: SQL on embedded ClickHouse, backup scripts against stub PostgreSQL tools, RabbitMQ policies through a validator. See `CLAUDE.md` for commands and baseline results.

## Credits and license

Caveman compression style by JuliusBrussee; simplest-fix-first ladder from ponytail. Apache License 2.0, see `LICENSE`.
