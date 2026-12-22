# dba-ops-runbook

A Claude skill for database and infrastructure work. Paste an error, ask for a command, or ask for a runbook, and Claude answers in the shape that fits the request.

It covers PostgreSQL, MySQL/MariaDB, MongoDB, ClickHouse, Apache Kafka, RabbitMQ, Ansible, Authentik, Linux, cron and logrotate.

## Requirements

**To use the skill**
- **Claude Code**, or **claude.ai with skills enabled** for your account or organization.
- **Docs connectors (recommended).** Without them the skill still answers from training, and every version-specific answer carries the line `⚠️ No connector for [tech]; from training, may lag docs`. The skill calls these MCP servers by tool name, so connect them under these names:

  | Connector | Tools the skill calls | Used for |
  |---|---|---|
  | context7 | `resolve-library-id`, `query-docs` | PostgreSQL, MySQL/MariaDB, MongoDB, RabbitMQ, Kafka |
  | ClickHouse docs | `search_ClickHouse_documentation`, `fetch_ClickHouse_documentation`, `search_ClickHouse_code` | ClickHouse |
  | deepwiki | `ask_question`, `read_wiki_structure` | Kafka, Ansible, Authentik, MongoDB fallback |

- **No shell access needed.** The skill writes commands for you to run. In Check mode it replies with the probe and does not run it.

**To upload to claude.ai**
- The `description` in `SKILL.md` must be at most 1024 characters, or the upload is rejected.
- A plugin upload needs a `.claude-plugin/plugin.json` manifest. `./package.sh` builds a valid zip and checks the description length. It needs bash and Python 3.

**To run the tests** (only if you change the skill)
- Python 3 (tested on 3.13) with `chdb` and `ruff`: `pip install chdb ruff`.
- For the evals: Claude Code v2.1.269 or later, and on Linux `bubblewrap` and `socat` (the eval sandbox refuses to run without them). Eval runs are billed: about $5 for 9 runs of each of the 4 tests.

## Install

**Claude Code:** clone into your personal skills folder.

```bash
git clone https://github.com/Heroidjsjs/claude-dba-ops-skill ~/.claude/skills/dba-ops-runbook
```

To use it in one project only, clone into `.claude/skills/dba-ops-runbook/` in that project.

**Claude.ai:** upload `SKILL.md` as a skill, or run `./package.sh` and upload `dist/dba-ops-runbook.zip` as a plugin.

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
