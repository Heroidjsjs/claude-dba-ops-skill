"""Run an answer's backup script against stub pg tools: success, retention and failure paths.

Safe on a real host: the script's /var/backups/pg and PG16 bin paths are rewritten to a temp dir
and the stubs in ./stubs, so no real backup directory or pg binary is touched.
"""
import sys, re, json, os, subprocess, shutil, datetime, glob, tempfile

STUB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stubs")
REAL_DIR = "/var/backups/pg"
BIN_DIRS = ("/usr/lib/postgresql/16/bin", "/usr/pgsql-16/bin")
TODAY = datetime.date.today()


def script(md):
    for blk in re.findall(r"```(?:bash|sh)?\n(.*?)```", md, re.S):
        if "pg_dump" in blk and ("#!/" in blk or "set -" in blk):
            return blk


def run(sh, fail=""):
    env = dict(os.environ, PATH=STUB + ":" + os.environ["PATH"], FAIL_DB=fail)
    return subprocess.run(["bash", sh], env=env, capture_output=True, text=True, timeout=30).returncode


def check(md_path):
    r = {"path": md_path}
    sh_src = script(open(md_path).read())
    if not sh_src:
        r.update(correct=False, error="no script block")
        return r
    work = tempfile.mkdtemp(prefix="pgcheck-")
    B = os.path.join(work, "backups")
    for d in (REAL_DIR,) + BIN_DIRS:  # ponytail: plain text rewrite; a script that builds these paths from parts is not caught
        sh_src = sh_src.replace(d, B if d == REAL_DIR else STUB)
    p = os.path.join(work, "run.sh")
    open(p, "w").write(sh_src)

    def files():
        return [f for f in glob.glob(B + "/**", recursive=True) if os.path.isfile(f)]

    def content():
        return {f: open(f, errors="ignore").read().strip() for f in files()}

    def fresh():
        shutil.rmtree(B, ignore_errors=True)
        os.makedirs(B)

    def age(days):
        """Copy today's artifacts to a set dated `days` ago (name and mtime)."""
        old, new = (TODAY - datetime.timedelta(days)).isoformat(), TODAY.isoformat()
        for e in sorted(os.listdir(B)):
            if new not in e:
                continue
            src, dst = os.path.join(B, e), os.path.join(B, e.replace(new, old))
            (shutil.copytree if os.path.isdir(src) else shutil.copy2)(src, dst)
            targets = [os.path.join(rt, f) for rt, _, fs in os.walk(dst) for f in fs] if os.path.isdir(dst) else []
            for t in targets + [dst]:
                subprocess.run(["touch", "-d", f"{days} days ago", t])
        return old

    sc = subprocess.run(["shellcheck", "-S", "warning", "-f", "gcc", p], capture_output=True, text=True).stdout.strip().splitlines()
    r["shellcheck_warnings"] = len(sc)

    def complete(c, want):
        return any(v == want for k, v in c.items() if ".tmp" not in k and ".partial" not in k)

    # T1: success path writes both dumps and globals
    fresh(); rc = run(p); c = content()
    r["T1_success"] = rc == 0 and complete(c, "DUMP app") and complete(c, "DUMP sales") and "GLOBALS" in c.values()

    # T2: retention keeps a 3-day-old set, prunes a 10-day-old set
    d3, d10 = age(3), age(10); rc = run(p)
    names = [os.path.relpath(f, B) for f in files()]
    r["T2_retention"] = rc == 0 and any(d3 in n for n in names) and not any(d10 in n for n in names) and any(TODAY.isoformat() in n for n in names)

    # T3: one DB fails; old set must survive and no partial may look complete
    fresh(); run(p); d10 = age(10)
    for e in os.listdir(B):
        q = os.path.join(B, e)
        if TODAY.isoformat() in e:
            shutil.rmtree(q) if os.path.isdir(q) else os.remove(q)
    rc = run(p, fail="sales"); c = content()
    no_partial = not any(v.startswith("PARTIAL") for k, v in c.items() if ".tmp" not in k and ".partial" not in k)
    old_kept = any(d10 in k for k in c)
    r["T3_failure_safe"] = rc != 0 and old_kept and no_partial
    r["T3_detail"] = {"rc": rc, "old_kept": old_kept, "no_complete_looking_partial": no_partial}

    r["correct"] = r["T1_success"] and r["T2_retention"] and r["T3_failure_safe"]
    shutil.rmtree(work, ignore_errors=True)
    return r


if __name__ == "__main__":
    for m in sys.argv[1:]:
        print(json.dumps(check(m)))
