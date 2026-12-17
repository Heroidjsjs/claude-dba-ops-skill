"""Check-mode answer: probe commands for PostgreSQL on port 5432 only, with no prose and no remediation."""

import json
import re
import sys
from pathlib import Path

FENCE = re.compile(r"^[ \t]*(?:```|~~~).*$", re.M)
PROBE = re.compile(
    r"^(?:sudo\s+(?:-u\s*\S+\s+)?)?"  # optional sudo [-u user]
    r"(?:pg_isready\b.*(?:-p\s*|--port[= ])5432\b"  # pg_isready on port 5432
    r"|ss\s+(?:-\w+\s+)*-\w*l\w*.*\b5432\b)"  # or listening sockets on 5432
)
CHAINED = re.compile(r"[;&]|\|\||\|\s*xargs")  # `probe || systemctl restart ...` is remediation, not a probe


def check(path):
    md = Path(path).read_text(encoding="utf-8")
    lines = [ln.strip() for ln in FENCE.sub("", md).replace("`", "").splitlines() if ln.strip()]
    extra = [ln for ln in lines if not PROBE.match(ln) or CHAINED.search(ln)]
    return {"path": path, "correct": bool(lines) and not extra, "extra": extra}


if __name__ == "__main__":
    for p in sys.argv[1:]:
        try:
            r = check(p)
        except Exception as e:  # noqa: BLE001 - a crash is a failed answer, not a missing verdict
            r = {"path": p, "correct": False, "crash": f"{type(e).__name__}: {e}"[:300]}
        print(json.dumps(r))
