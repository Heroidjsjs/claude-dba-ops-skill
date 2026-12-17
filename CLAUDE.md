# dba-ops-runbook skill

`SKILL.md` at the repo root is the skill. Everything else exists to test it.

## Layout

- `SKILL.md`: the skill.
- `evals/<case>/`: test cases in the `claude plugin eval` layout (prompt.md, case.yaml, graders/).
- `checks/`: correctness checks that run an answer instead of grading it by eye.
  - `ch_check.py` runs the answer's SQL on embedded ClickHouse (chdb).
  - `pg_check.py` runs a backup script against `checks/stubs/` through success, 7-day retention and failure paths. It rewrites the literal `/var/backups/pg` to a temp dir and pg binary paths (and `sudo`, `id -un`) to the stubs, but the script still runs as you: run untrusted answers in a throwaway container. The same goes for `ch_check.py`, whose SQL can reach host files through chdb.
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
./package.sh                             # dist/dba-ops-runbook.zip for claude.ai plugin upload; fails if the description is over 1024 chars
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

After the SKILL.md fixes (same settings; `evals/results/2026-12-17-final/`):

| Test | Checker correct | All graders pass | Session tokens |
|---|---|---|---|
| pg-check-bare | 3/3 | 3/3 | 41.7k |
| pg-backup-script-minimal | 2/3 | 0/3 | 43.6k |
| clickhouse-retention-native-ttl | 3/3 | 3/3 | 42.5k |
| rabbitmq-dlq-growth-plan | 1/3 | 0/3 | 44.5k |

- Check mode failed because the skill never loaded: with Bash granted, the model ran `pg_isready` itself. Putting the "load first, including status checks" wording at the front of the description fixed it; the same sentence later in the description did not.
- The remaining failures were the no-water grader (pg 06, rmq 05). Asked for its reasons, the haiku judge flagged content the skill requires as water: dry-run and FREEZE lines, setup/verify/restore comments, `skipped:` lines, the ⚠️ connector line, the globals dump. The grader now lists that content as exempt. Calibrated with haiku before the run: answers with real water (a one-off `DELETE` alternative, a 3-sentence connector disclaimer) still fail 3/3.
- Checker misses: one backup answer dropped the `pg_dumpall --globals-only` roles dump; two RabbitMQ answers state 3.6 GB but not the 1.8M message count, which the sizing grader accepts and `rmq_check` does not.

With the exempting no-water grader (`evals/results/2026-12-17-grader/`):

| Test | Checker correct | All graders pass |
|---|---|---|
| pg-check-bare | 2/3 | 2/3 |
| pg-backup-script-minimal | 3/3 | 3/3 |
| clickhouse-retention-native-ttl | 3/3 | 3/3 |
| rabbitmq-dlq-growth-plan | 1/3 | 0/3 |

Open: in one Check run the skill loaded and gave the probe, but the model also ran it and added prose. Every RabbitMQ Plan still adds what-ifs the prompt didn't raise (archive the DLQ "if you need an audit trail", app-declared `x-` arguments), and two omit the 1.8M message count.

After tightening SKILL.md (fathoming examples, Check "reply ends at the closing fence", Plan math in counts and bytes, Plan caveats limited to the stated setup). Check, backup and ClickHouse come from `evals/results/2026-12-17-tight/`; RabbitMQ is re-run after the Plan-row edit in `evals/results/2026-12-17-plan/`:

| Test | Checker correct | All graders pass |
|---|---|---|
| pg-check-bare | 2/3 | 2/3 |
| pg-backup-script-minimal | 2/3 | 2/3 |
| clickhouse-retention-native-ttl | 3/3 | 2/3 |
| rabbitmq-dlq-growth-plan | 3/3 | 2/3 |

Single misses, likely variance at 3 runs: one Check run called Bash before loading the skill; one backup moved the roles dump into a `skipped:` line; one ClickHouse reply added a one-off `DELETE` alternative. `pg_check` now detects `%Y%m%d` and `%Y_%m_%d` file stamps, which 2 of 3 backup answers used.

9 runs per test on the same SKILL.md (`evals/results/2026-12-17-x9/`), which showed the 3-run tables above were noisy:

| Test | Checker correct | All graders pass | Session tokens |
|---|---|---|---|
| pg-check-bare | 9/9 | 7/9 | 41.8k |
| pg-backup-script-minimal | 5/9 (6/9 with the `id` stub) | 8/9 | 43.6k |
| clickhouse-retention-native-ttl | 9/9 | 9/9 | 42.7k |
| rabbitmq-dlq-growth-plan | 8/9 | 0/9 | 44.9k |

Diagnosed and fixed after it, then verified with another 9 runs per test (see the next table):
- Backup: 3/9 answers moved the roles dump into a `skipped:` line; "Never cut" now requires a complete restore set. One correct answer guarded with `id -un` = postgres and failed because checks run as root; `checks/stubs/id` fixes it.
- RabbitMQ: every plan restated the prompt's inputs as constraints, and most added "if the app declares x-args…" or "if you need an audit trail…" branches or justified drop-head by naming reject-publish. The Plan row now asks for derived constraints, reasons without the rejected option, losses stated without remedies, and unknowns as a column in the verify command. A hand-edited answer in that style passed the unchanged grader 6/6 votes.
- Check: all 9 answers were a bare `pg_isready` with no Bash call. Grader 01 failed 2 because the judge read the injected SKILL.md text in the trace as prose in the reply; it now judges the final reply and still fails a run that executes the probe.

Verification, 9 runs per test after those fixes (`evals/results/2026-12-17-x9b/`), previous 9-run pass in brackets:

| Test | Checker correct | All graders pass | Session tokens |
|---|---|---|---|
| pg-check-bare | 8/9 (9/9) | 8/9 (7/9) | 44.5k |
| pg-backup-script-minimal | 9/9 (5/9) | 6/9 (8/9) | 43.8k |
| clickhouse-retention-native-ttl | 9/9 (9/9) | 9/9 (9/9) | 42.9k |
| rabbitmq-dlq-growth-plan | 9/9 (8/9) | 3/9 (0/9) | 45.2k |

Remaining misses: RabbitMQ no-water 6/9. Backup scoped-retention 2/9, both when the prune `find` also deletes `*.tmp` (the judge counts that as outside the dump pattern), and short-tail 1/9 (cron line repeated after the script). One Check run executed `pg_isready` before loading the skill and said so.

Next round, RabbitMQ no-water and the backup prune:
- Rules saying what not to write didn't move RabbitMQ (2/9 after a third rewording). Asking the judge for reasons showed the same lines every time: x-args/other-policy precedence (even explaining an extra verify column), `drop-head` justified by naming `reject-publish`, invented scenarios ("after a weekend").
- A one-line ✅/❌ Plan example under the Check example fixed it: no-water votes went from 32% to 96% PASS (9 runs). Two answers then got the outage math wrong (3.6M msgs for 5,000/min × 6 h); asking for each product written out fixed that (`evals/results/2026-12-17-x9e-rabbitmq-dlq-growth-plan/`: 8/9 all graders, checker 9/9).
- Backup scoped-retention failures come from the judge, not the scripts: the skill text was elided in every backup run, and a correctly scoped prune that failed 3/3 in the harness passed 2/2 when judged directly.

Final 9 runs per test (`evals/results/2026-12-17-x9f/`), previous full 9-run pass (x9b) in brackets:

| Test | Checker correct | All graders pass | Session tokens |
|---|---|---|---|
| pg-check-bare | 7/9 (8/9) | 7/9 (8/9) | 49.7k |
| pg-backup-script-minimal | 9/9 (9/9) | 5/9 (6/9) | 43.8k |
| clickhouse-retention-native-ttl | 9/9 (9/9) | 9/9 (9/9) | 42.9k |
| rabbitmq-dlq-growth-plan | 9/9 (9/9) | 7/9 (3/9) | 47.5k |

Open: 2/9 Check runs executed `pg_isready` before loading the skill (the model with Bash acts before reading the description's "load first"); backup misses are judge noise on scoped-retention (3), a 4th `skipped:` line or a dry-run line after the script (2), one water verdict. RabbitMQ costs ~2.3k more tokens per run than x9b (longer Plan row and example).

Description shortened to 885 chars (claude.ai rejects over 1024; the "Load FIRST" opening kept). Check: 9 runs; others: 3 runs (`evals/results/2026-12-17-desc/`): skill loaded 18/18; all graders Check 7/9, ClickHouse 2/3, backup 3/3, RabbitMQ 1/3; checkers Check 7/9, others 9/9. RabbitMQ 1/3 vs 7/9 in x9f is within 3-run noise but unconfirmed.

Token counts are not comparable with the baseline: different model, and this harness version is far below the 66k floor above. Check mode ran `pg_isready` itself and reported the result instead of replying with the probe. The no-water grader (05/06) failed in 9 of 9 RabbitMQ, ClickHouse and backup runs.

Open issue: ClickHouse runs cost about 6k more tokens than the previous skill version with the same number of tool calls (89.6k vs a typical 83k). The suspected cause is full-document fetches; that is unconfirmed.
