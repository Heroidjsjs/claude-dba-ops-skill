"""Each checker must pass every known-good answer and fail every known-bad one.

Fixtures are named <checker>[_case].md: known-good/pg_sudo.md runs through pg_check.py.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

D = Path(__file__).resolve().parent
bad = 0
for md in sorted(D.glob("known-*/*.md")):
    chk, want = re.split(r"[_.]", md.name)[0] + "_check.py", md.parent.name == "known-good"
    out = subprocess.run([sys.executable, "-I", D / chk, md], stdout=subprocess.PIPE, text=True, check=False)
    res = json.loads(out.stdout.splitlines()[-1]) if out.stdout.strip() else {}
    ok = res.get("correct") is want and "crash" not in res  # a crash is never a pass
    bad += not ok
    err = "".join(f"  {k}={res[k]}" for k in ("error", "crash") if k in res)
    print(f"{'ok  ' if ok else 'FAIL'} {chk:13} {md.relative_to(D)!s:40} correct={res.get('correct')} want={want}{err}")
sys.exit(bad)
