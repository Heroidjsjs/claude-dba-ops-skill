# dba-ops-runbook skill

`SKILL.md` at the repo root is the skill. Everything else exists to test it.

## Layout

- `SKILL.md`: the skill.
- `evals/<case>/`: test cases in the `claude plugin eval` layout (prompt.md, case.yaml, graders/).
- `checks/`: correctness checks that run an answer instead of grading it by eye.
  - `ch_check.py` runs the answer's SQL on embedded ClickHouse (chdb).
  - `pg_check.py` runs a backup script against `checks/stubs/` through success, 7-day retention and failure paths. It rewrites `/var/backups/pg` and the PG16 bin paths to a temp dir, so it never touches a real host.
  - `rmq_check.py` parses `rabbitmqctl set_policy` and validates keys, values and sizing math.
  - `chk_check.py` checks that a Check-mode answer is a probe only.
  - `selftest.py` makes every checker pass `known-good/` and fail `known-bad/`. Run it after editing a checker.

## Editing SKILL.md

- The "Never cut" list must survive every brevity edit. In earlier rounds, brevity rules silently dropped the ClickHouse `FREEZE` before a purge and the `.tmp`-then-`mv` write in a backup script; graders 06/07 exist for that reason.
- After an edit, run the evals and the checks on the new outputs. Compare tokens over at least 3 runs per version: a single run of the same test ranged from 98k to 116k tokens.
- About 66k tokens per run is fixed harness overhead (the Check test floor). Only the rest responds to skill edits.

## Commands

```bash
pip install chdb shellcheck-py           # once
python3 checks/selftest.py               # checker sanity
python3 checks/ch_check.py answer.md     # one answer; prints JSON with "correct"
claude plugin eval . --allow-tools Write,Edit,Bash   # evals, Claude Code v2.1.269+; real billed runs
```

## Baseline (Dec 2026, 3 runs per test)

| Test | Correct | Answer tokens (≈ chars/4) | Session tokens |
|---|---|---|---|
| pg-check-bare | 3/3 | 11 | 64.3k |
| pg-backup-script-minimal | 3/3 | 527 | 71.5k |
| clickhouse-retention-native-ttl | 3/3 | 220 | 89.6k |
| rabbitmq-dlq-growth-plan | 3/3 | 923 | 77.4k |

Open issue: ClickHouse runs cost about 6k more tokens than the previous skill version with the same number of tool calls (89.6k vs a typical 83k). The suspected cause is full-document fetches; that is unconfirmed.
