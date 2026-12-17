# dba-ops-runbook skill

`SKILL.md` at the repo root is the skill. Everything else exists to test it.

## Layout

- `SKILL.md`: the skill.
- `evals/<case>/`: test cases in the `claude plugin eval` layout (prompt.md, case.yaml, graders/).
- `checks/`: correctness checks that run an answer instead of grading it by eye.
  - `ch_check.py` runs the answer's SQL on embedded ClickHouse (chdb).
  - `pg_check.py` runs a backup script against `checks/stubs/` through success, 7-day retention and failure paths. It rewrites the literal `/var/backups/pg` to a temp dir and pg binary paths (and `sudo`) to the stubs, but the script still runs as you: run untrusted answers in a throwaway container. The same goes for `ch_check.py`, whose SQL can reach host files through chdb.
  - `rmq_check.py` parses `rabbitmqctl set_policy` and validates keys, values and sizing math.
  - `chk_check.py` checks that a Check-mode answer is a probe only.
  - `selftest.py` makes every checker pass `known-good/` and fail `known-bad/`. Run it after editing a checker. Fixtures are named `<checker>[_case].md` (`known-bad/pg_prune_first.md` runs through `pg_check.py`); add one per checker fix.

## Editing SKILL.md

- The "Never cut" list must survive every brevity edit. In earlier rounds, brevity rules silently dropped the ClickHouse `FREEZE` before a purge and the `.tmp`-then-`mv` write in a backup script; graders 06/07 exist for that reason.
- After an edit, run the evals and the checks on the new outputs. Compare tokens over at least 3 runs per version: a single run of the same test ranged from 98k to 116k tokens.
- About 66k tokens per run is fixed harness overhead (the Check test floor). Only the rest responds to skill edits.

## Commands

```bash
pip install chdb ruff                    # once; evals on Linux also need: apt install bubblewrap socat
python3 checks/selftest.py               # checker sanity
ruff check checks && ruff format --check checks   # lint; config in ruff.toml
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

Re-run 2026-12-17 with the stricter checks (eval default model claude-sonnet-5-5, `--ablation none`, 3 runs per test; answers and `run.json.gz` in `evals/results/2026-12-17/`):

| Test | Checker correct | All graders pass | Session tokens |
|---|---|---|---|
| pg-check-bare | 0/3 | 0/3 | 39.0k |
| pg-backup-script-minimal | 3/3 | 0/3 | 43.2k |
| clickhouse-retention-native-ttl | 3/3 | 0/3 | 42.6k |
| rabbitmq-dlq-growth-plan | 2/3 | 0/3 | 44.6k |

Token counts are not comparable with the baseline: different model, and this harness version is far below the 66k floor above. Check mode ran `pg_isready` itself and reported the result instead of replying with the probe. The no-water grader (05/06) failed in 9 of 9 RabbitMQ, ClickHouse and backup runs.

Open issue: ClickHouse runs cost about 6k more tokens than the previous skill version with the same number of tool calls (89.6k vs a typical 83k). The suspected cause is full-document fetches; that is unconfirmed.
