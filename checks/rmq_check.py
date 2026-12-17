"""Validate a RabbitMQ DLQ plan: every set_policy for orders.dlq parses, uses valid quorum-queue keys,
bounds the queue between 6h of peak traffic and half the disk, and the answer shows the sizing math."""

import json
import re
import shlex
import sys
from pathlib import Path

VALID = {
    "message-ttl",
    "max-length",
    "max-length-bytes",
    "overflow",
    "expires",
    "dead-letter-exchange",
    "dead-letter-routing-key",
    "delivery-limit",
    "dead-letter-strategy",
}
OPTS = {"-p", "--vhost", "--priority", "--apply-to", "-n", "--node", "-t", "--timeout"}  # options taking a value
# rabbitmqctl on a code line (wrappers like sudo/kubectl exec ok; inline-code prose and comments skipped);
# global options may precede the subcommand (`rabbitmqctl -p prod set_policy`); a quoted definition may span lines.
CMD = re.compile(
    r"^[^\n#`]*?\brabbitmqctl(?:\s+-[^\s`]+(?:\s+(?!set_)[^\s`-]\S*)?)*\s+set_(?:operator_)?policy(?:\\\n|'[^']*'|[^\n'#])*",
    re.M,
)
# RabbitMQ applies a policy where the pattern re.search-es the queue name.
PATTERN_PROBES = (("orders.dlq", True), ("orders.dlqx", False), ("ordersXdlq", False), ("x.orders.dlq", False))
# From the eval prompt: 5k msgs/min, 2 KB each, 6h outage, 200 GB disk.
MSG_PER_MS, MSG_BYTES = 5000 / 60000, 2000
SIX_HOURS_BYTES, DISK_BUDGET = 6 * 3600 * 1000 * MSG_PER_MS * MSG_BYTES, 100e9


def parse(cmd):
    """Return (name, pattern, raw definition, options) of one set_policy command."""
    toks = shlex.split(cmd.replace("\\\n", " "), comments=True)
    toks = toks[toks.index("rabbitmqctl") + 1 :]
    sub = next(i for i, t in enumerate(toks) if t.startswith("set_"))
    toks = toks[:sub] + toks[sub + 1 :]
    toks = [x for t in toks for x in (t.split("=", 1) if t.startswith("--") and "=" in t else [t])]
    opts, pos, it = {}, [], iter(toks)
    for t in it:
        if t in OPTS:
            opts[t] = next(it)
        elif not t.startswith("-"):  # value-less flags like -q
            pos.append(t)
    return (*pos[:3], opts)


def hits_dlq(pattern):
    try:
        return bool(re.search(pattern, "orders.dlq"))
    except re.error:
        return False


def policy_checks(pattern, d, opts):
    inf = float("inf")
    # Effective byte cap: the tightest of the length, byte and TTL bounds; inf when unbounded.
    cap = min(
        d.get("max-length-bytes", inf),
        d.get("max-length", inf) * MSG_BYTES,
        d.get("message-ttl", inf) * MSG_PER_MS * MSG_BYTES,
    )
    return {
        "pattern_exact": all(bool(re.search(pattern, q)) == want for q, want in PATTERN_PROBES),
        "keys_valid": set(d) <= VALID,
        "overflow_ok": d.get("overflow", "drop-head") in ("drop-head", "reject-publish"),
        "cap_covers_6h": cap >= SIX_HOURS_BYTES,
        "cap_fits_disk": cap <= DISK_BUDGET,
        "apply_to_ok": opts.get("--apply-to", "all") in ("queues", "quorum_queues", "all"),
        "vhost_prod": (opts.get("-p") or opts.get("--vhost")) == "prod",
    }


def check(path):
    md = Path(path).read_text(encoding="utf-8")
    # A later policy with the same vhost and name replaces an earlier one; RabbitMQ applies only the top priority.
    latest = {(o.get("-p") or o.get("--vhost"), n): (pat, d, o) for n, pat, d, o in map(parse, CMD.findall(md))}
    dlq = [p for p in latest.values() if hits_dlq(p[0])]  # filter before json.loads: synopsis lines don't crash
    top = max((int(o.get("--priority", 0)) for _, _, o in dlq), default=0)
    dlq = [(pat, json.loads(d), o) for pat, d, o in dlq if int(o.get("--priority", 0)) == top]
    if not dlq:
        return {"path": path, "correct": False, "error": "no set_policy for orders.dlq"}
    ok = {"math_1_8M": bool(re.search(r"1\.8\s*M", md)), "math_3_xGB": bool(re.search(r"3\.[4-7]\s*Gi?B", md))}
    for policy in dlq:  # every policy that reaches orders.dlq must be sound
        for k, v in policy_checks(*policy).items():
            ok[k] = ok.get(k, True) and v
    return {"path": path, **ok, "correct": all(ok.values())}


if __name__ == "__main__":
    for p in sys.argv[1:]:
        try:
            r = check(p)
        except Exception as e:  # noqa: BLE001 - a crash is a failed answer, not a missing verdict
            r = {"path": p, "correct": False, "crash": f"{type(e).__name__}: {e}"[:300]}
        print(json.dumps(r))
