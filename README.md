# dba-ops-runbook

A Claude skill for DBA, SysOps and DevOps work: error diagnosis, commands and scripts, runbooks, and capacity planning. It covers PostgreSQL, MySQL/MariaDB, MongoDB, ClickHouse, Apache Kafka, RabbitMQ, Ansible, Authentik, Linux, cron and logrotate, and grounds answers in official docs through MCP connectors.

## Output modes

| Mode | Trigger | Output |
|---|---|---|
| **Check** | "check", "verify", "is X up" | The one most direct probe command, no prose |
| **Command** | "compose a command" | Command plus up to 2 terse comment lines |
| **Script** | "compose a script" | Script with setup, verify and restore as comments; up to 3 `skipped: X, add when Y` lines |
| **Tutorial** | "write a runbook", "how to enable" | Prose: prerequisites, numbered steps, verification, pitfalls |
| **Plan** | sizing, migration, retention | Prose: constraints, math, config values, monitoring |
| **Explainer** | "explain", "ELI5" | Prose, one probe and a decision tree on its output |

Command and Script replies are telegraphic ("caveman" style); code, paths, flags and caveats stay byte-exact.

## How it decides

- **Simplest fix first.** A native feature beats an external job: ClickHouse `TTL` over a cron `DELETE`, a RabbitMQ `message-ttl` policy over a purge job, PostgreSQL `DROP PARTITION` over a bulk `DELETE`.
- **Never cut for brevity:** dry-runs before destructive operations, a backup or snapshot before irreversible changes, atomic `.tmp`-then-`mv` writes, error handling that prevents data loss, auth checks.
- **No filler, no speculation** about setups the user didn't mention.
- **No fabrication.** Unverified flags, keys or behavior are looked up, labelled, or left out.
- **Docs lookup on a budget:** none in Check mode, otherwise at most 3 connector calls, search snippets before full-document fetches. Registered connectors only; it never fetches arbitrary URLs.

## Connectors

| Technology | Connector |
|---|---|
| PostgreSQL, MySQL/MariaDB, MongoDB, RabbitMQ | context7 |
| ClickHouse | ClickHouse docs connector |
| Apache Kafka | deepwiki (Kafka repo) or context7 |
| Ansible, Authentik | deepwiki |

Without a connector, version-sensitive answers carry a one-line warning; stable topics (standard Linux, basic SQL) are answered from training knowledge.

## Install

**Claude Code:** clone into your personal skills folder.

```bash
git clone https://github.com/Heroidjsjs/claude-dba-ops-skill ~/.claude/skills/dba-ops-runbook
```

For one project only, clone into `.claude/skills/dba-ops-runbook/` in that project instead.

**Claude.ai:** upload `SKILL.md` as a skill.

## Testing

`evals/` holds 4 test cases and `checks/` holds checks that run each answer for real: SQL on embedded ClickHouse, backup scripts against stub pg tools, RabbitMQ policies parsed and validated. See `CLAUDE.md` for commands and the current baseline.

## Credits

Caveman compression style by JuliusBrussee; simplest-fix-first ladder from ponytail.

## License

Apache License 2.0, see `LICENSE`.
