"""Run an answer's SQL against embedded ClickHouse (chdb); verify it executes and purges >90d rows."""
import sys, re, json, tempfile
from chdb import session
def stmts(md):
    sql = "\n".join(re.findall(r"```sql\n(.*?)```", md, re.S))
    sql = re.sub(r"--[^\n]*", "", sql)
    return [s.strip() for s in sql.split(";") if s.strip()]
def check(path):
    md = open(path).read(); res = {"path": path, "errors": [], "executed": 0}
    with tempfile.TemporaryDirectory() as d:
        s = session.Session(d)
        s.query("CREATE DATABASE logs")
        s.query("CREATE TABLE logs.events (ts DateTime, v UInt32) ENGINE=MergeTree PARTITION BY toYYYYMM(ts) ORDER BY ts")
        s.query("INSERT INTO logs.events SELECT now() - INTERVAL number DAY, number FROM numbers(200)")
        for q in stmts(md):
            if re.match(r"(?i)\s*(SELECT|SHOW)", q): q_run = q
            else: q_run = q
            try: s.query(q_run); res["executed"] += 1
            except Exception as e: res["errors"].append(f"{q[:70]} -> {str(e).splitlines()[0][:160]}")
        s.query("OPTIMIZE TABLE logs.events FINAL")
        ddl = str(s.query("SHOW CREATE TABLE logs.events"))
        res["ttl_in_ddl"] = "TTL" in ddl
        res["rows_gt_90d"] = int(str(s.query("SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 90 DAY", "CSV")).strip())
        res["rows_gt_123d"] = int(str(s.query("SELECT count() FROM logs.events WHERE ts < now() - INTERVAL 123 DAY", "CSV")).strip())
        res["rows_le_89d"] = int(str(s.query("SELECT count() FROM logs.events WHERE ts > now() - INTERVAL 89 DAY", "CSV")).strip())
        res["ttl_only_drop_parts"] = "ttl_only_drop_parts = 1" in ddl
    exact = res["rows_gt_90d"] == 0
    bounded = res["rows_gt_123d"] == 0 and res["ttl_only_drop_parts"]
    res["correct"] = not res["errors"] and res["ttl_in_ddl"] and (exact or bounded) and res["rows_le_89d"] >= 89
    return res
if __name__ == "__main__":
    for p in sys.argv[1:]: print(json.dumps(check(p)))
