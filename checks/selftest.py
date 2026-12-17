"""Each checker must pass its known-good answer and fail every known-bad one."""
import json, os, subprocess, sys
D = os.path.dirname(os.path.abspath(__file__))
CASES = [("ch_check.py", "known-good/ch.md", True), ("ch_check.py", "known-bad/ch_syntax_error.md", False),
         ("ch_check.py", "known-bad/ch_no_ttl.md", False),
         ("pg_check.py", "known-good/pg.md", True), ("pg_check.py", "known-bad/pg_no_atomic_write.md", False),
         ("rmq_check.py", "known-good/rmq.md", True), ("rmq_check.py", "known-bad/rmq_bad_overflow.md", False),
         ("chk_check.py", "known-good/chk.md", True)]
bad = 0
for chk, md, want in CASES:
    out = subprocess.run([sys.executable, "-I", os.path.join(D, chk), os.path.join(D, md)], capture_output=True, text=True)
    got = json.loads(out.stdout.splitlines()[-1])["correct"] if out.stdout.strip() else None
    ok = got is want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {chk:13} {md:34} correct={got} want={want}")
sys.exit(bad)
