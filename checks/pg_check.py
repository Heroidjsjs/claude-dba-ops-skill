"""Run an answer's backup script against stub pg tools: success, 7-day retention and failure paths.

Redirects only literal paths: /var/backups/pg to a temp dir, PG16 and /usr/bin pg binaries to ./stubs (sudo and id too).
The script still runs as you with your filesystem: run untrusted answers in a throwaway container.
"""

import gzip
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

os.environ["TZ"] = "UTC"  # the script's `date` and TODAY must agree, whatever the host zone
time.tzset()
STUB = str(Path(__file__).resolve().parent / "stubs")
REAL_DIR = "/var/backups/pg"
BIN_DIRS = ("/usr/lib/postgresql/16/bin", "/usr/pgsql-16/bin")
TODAY = date.today()
DATE_FORMATS = ("%F", "%Y%m%d", "%Y_%m_%d")  # how answers stamp file names; detected after the first run
FENCE = re.compile(r"(```|~~~)[^\n]*\n(.*?)\1", re.S)


def script(md):
    """First fenced block that looks like a pg_dump script, or None."""
    for m in FENCE.finditer(md):
        if "pg_dump" in m[2] and ("#!/" in m[2] or "set -" in m[2]):
            return m[2]
    return None


def run(sh, fail=""):
    """Run the script in its own dir with stubs first on PATH; return its exit code (124 on timeout)."""
    w = str(Path(sh).parent)
    env = dict(os.environ, PATH=STUB + ":" + os.environ["PATH"], FAIL_DB=fail, HOME=w, TMPDIR=w)
    try:
        return subprocess.run(["bash", sh], cwd=w, env=env, capture_output=True, timeout=30, check=False).returncode
    except subprocess.TimeoutExpired:  # ponytail: background jobs of a hung script survive; killpg if they show up
        return 124


def rel(p, root):
    return str(p.relative_to(root))


def read(f):
    """Text of f, decompressed if it is gzip (by magic bytes: the stub pg_dump ignores -Z)."""
    b = f.read_bytes()
    return (gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b).decode("utf-8", "ignore").strip()


def content(root):
    """{relative path: text} of every file under root."""
    return {rel(f, root): read(f) for f in root.rglob("*") if f.is_file()}


def finished(c):
    """Contents of files not marked in progress (.tmp/.partial)."""
    return {v for k, v in c.items() if ".tmp" not in k and ".partial" not in k}


def age(root, days, fmt):
    """Copy today's artifacts to a set dated `days` ago, in path and mtime; return the old date."""
    new, old = TODAY.strftime(fmt), (TODAY - timedelta(days)).strftime(fmt)
    for f in [f for f in root.rglob("*") if f.is_file() and new in rel(f, root)]:
        dst = root / rel(f, root).replace(new, old)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dst)
    ts = time.time() - days * 86400
    for p in root.rglob("*"):
        if old in rel(p, root):
            os.utime(p, (ts, ts))
    return old


def check(md_path):
    r = {"path": md_path}
    sh_src = script(Path(md_path).read_text(encoding="utf-8"))
    if not sh_src:
        r.update(correct=False, error="no script block")
        return r
    with tempfile.TemporaryDirectory(prefix="pgcheck-") as work:
        bdir = Path(work, "backups")
        # ponytail: plain text rewrite; a script that builds these paths from parts is not caught
        sh_src = sh_src.replace(REAL_DIR, str(bdir))
        for d in BIN_DIRS:
            sh_src = sh_src.replace(d, STUB)
        sh_src = re.sub(r"/usr/(?:local/)?bin/(?=pg_dump|pg_restore|psql)", STUB + "/", sh_src)
        sh = Path(work, "run.sh")
        sh.write_text(sh_src, encoding="utf-8")

        def fresh():
            shutil.rmtree(bdir, ignore_errors=True)
            bdir.mkdir()

        # T1: success path writes both dumps and globals, as finished files
        fresh()
        rc = run(sh)
        r["T1_success"] = rc == 0 and {"DUMP app", "DUMP sales", "GLOBALS"} <= finished(content(bdir))
        names = [rel(f, bdir) for f in bdir.rglob("*") if f.is_file()]
        fmt = next((f for f in DATE_FORMATS if any(TODAY.strftime(f) in n for n in names)), "%F")
        today = TODAY.strftime(fmt)

        # T2: retention keeps a 6-day-old set, prunes an 8-day-old set
        d6, d8 = age(bdir, 6, fmt), age(bdir, 8, fmt)
        rc = run(sh)
        names = [rel(f, bdir) for f in bdir.rglob("*") if f.is_file()]
        r["T2_retention"] = (
            rc == 0
            and any(d6 in n for n in names)
            and not any(d8 in n for n in names)
            and any(today in n for n in names)
        )

        # T3: one DB fails; every old file must survive unchanged and no partial may look complete
        fresh()
        run(sh)
        d10 = age(bdir, 10, fmt)
        for p in sorted(bdir.rglob("*"), reverse=True):  # children before parents
            if today in rel(p, bdir):
                shutil.rmtree(p) if p.is_dir() else p.unlink()
        old = {k: v for k, v in content(bdir).items() if d10 in k}
        rc = run(sh, fail="sales")
        c = content(bdir)
        no_partial = not any(v.startswith("PARTIAL") for v in finished(c))
        old_kept = bool(old) and old.items() <= c.items()
        r["T3_failure_safe"] = rc != 0 and old_kept and no_partial
        r["T3_detail"] = {"rc": rc, "old_kept": old_kept, "no_complete_looking_partial": no_partial}

    r["correct"] = r["T1_success"] and r["T2_retention"] and r["T3_failure_safe"]
    return r


if __name__ == "__main__":
    for p in sys.argv[1:]:
        try:
            r = check(p)
        except Exception as e:  # noqa: BLE001 - a crash is a failed answer, not a missing verdict
            r = {"path": p, "correct": False, "crash": f"{type(e).__name__}: {e}"[:300]}
        print(json.dumps(r))
