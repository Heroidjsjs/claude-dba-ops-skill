"""Run an answer's SQL on embedded ClickHouse (chdb) and verify an ongoing 90-day retention.

SQL comes from ```sql blocks and from clickhouse-client -q/--query in other code blocks.

Answer SQL runs with full chdb rights as you (file(), INTO OUTFILE, ...):
run untrusted answers in a throwaway container.
"""

import json
import re
import sys
import tempfile
from pathlib import Path

from chdb import session

FENCE = re.compile(r"^[ \t]*(```|~~~)(\w*)[^\n]*\n(.*?)^[ \t]*\1", re.S | re.M)
# ponytail: quoted -q/--query only; escaped quotes or heredoc input (<<SQL) are not extracted
CLIENT_QUERY = re.compile(r"clickhouse(?:-client|\s+client)\b[^\n]*?(?:-q|--query)[ =]?([\"'])(.*?)\1", re.S)
# Rows sit at N days + 1 min: none on the exact 90-day second, and a day-granular TTL (toDate(ts) + ...) still
# keeps the 89-day row except in the first minute after midnight.
FILL = "INSERT INTO logs.events SELECT now() - INTERVAL number DAY - INTERVAL 1 MINUTE, number FROM numbers(200)"
KEPT_PER_FILL = 90  # rows aged 0 .. 89 days (+1 min)


def rows(s, sql):
    """The integers of a one-row query."""
    return [int(x) for x in str(s.query(sql, "CSV")).split(",")]


def statements(md):
    """SQL to run, in document order: whole ```sql blocks, and clickhouse-client queries from other blocks."""
    for _, lang, body in FENCE.findall(md):
        if lang.lower() == "sql":
            yield body
        else:
            yield from (q for _, q in CLIENT_QUERY.findall(body))


def check(path):
    md = Path(path).read_text(encoding="utf-8")
    res = {"path": path, "errors": []}
    with tempfile.TemporaryDirectory() as d:
        s = session.Session(d)
        s.query("SET max_execution_time = 20")
        s.query("CREATE DATABASE logs")
        s.query(
            "CREATE TABLE logs.events (ts DateTime, v UInt32) ENGINE=MergeTree PARTITION BY toYYYYMM(ts) ORDER BY ts"
        )
        s.query(FILL)
        for block in statements(md):
            try:
                s.query(block)  # ClickHouse splits statements and skips comments itself
            except Exception as e:  # noqa: BLE001 - any SQL error fails the answer
                res["errors"].append(f"{block.strip()[:70]} -> {str(e).splitlines()[0][:160]}")
        s.query(FILL)  # a second batch after the answer: only an ongoing TTL purges it, not a one-off DELETE
        s.query("OPTIMIZE TABLE logs.events FINAL")
        engine = str(s.query("SELECT engine_full FROM system.tables WHERE database='logs' AND name='events'", "TSV"))
        res["ttl"] = " TTL " in engine  # engine_full, not SHOW CREATE: defence in depth vs a COMMENT
        res["ttl_only_drop_parts"] = bool(re.search(r"ttl_only_drop_parts = (?:1|true)\b", engine))
        res["rows_gt_90d"], res["rows_le_90d"] = rows(
            s, "SELECT countIf(ts < now() - INTERVAL 90 DAY), countIf(ts >= now() - INTERVAL 90 DAY) FROM logs.events"
        )
        # ponytail: with ttl_only_drop_parts, counts can't tell an 89-day TTL from 90; parse the TTL if that matters
        (res["expired_partitions"],) = rows(
            s,
            "SELECT count() FROM (SELECT max(ts) m FROM logs.events GROUP BY _partition_id) "
            "WHERE m < now() - INTERVAL 90 DAY",
        )
    exact = res["rows_gt_90d"] == 0
    whole_parts = res["ttl_only_drop_parts"] and res["expired_partitions"] == 0
    res["correct"] = (
        not res["errors"] and res["ttl"] and res["rows_le_90d"] == 2 * KEPT_PER_FILL and (exact or whole_parts)
    )
    return res


if __name__ == "__main__":
    for p in sys.argv[1:]:
        try:
            r = check(p)
        except Exception as e:  # noqa: BLE001 - a crash is a failed answer, not a missing verdict
            r = {"path": p, "correct": False, "crash": f"{type(e).__name__}: {e}"[:300]}
        print(json.dumps(r))
