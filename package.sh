#!/bin/bash
# Build dist/dba-ops-runbook.zip for upload as a plugin (claude.ai): manifest + skills/dba-ops-runbook/SKILL.md.
set -euo pipefail
cd "$(dirname "$0")"
python3 - <<'PY'
import json, re, zipfile
from pathlib import Path
skill = Path("SKILL.md").read_text(encoding="utf-8")
desc = re.search(r'^description: "(.*)"$', skill, re.M)[1].replace('\\"', '"')
assert len(desc) <= 1024, f"SKILL.md description is {len(desc)} chars; the upload limit is 1024"
manifest = {
    "name": "dba-ops-runbook",
    "description": "DBA/SysOps/DevOps runbook skill: error diagnosis, commands and scripts, runbooks, capacity "
    "planning for PostgreSQL, MySQL, MongoDB, ClickHouse, Kafka, RabbitMQ, Linux, cron and logrotate.",
    "license": "Apache-2.0",
}
Path("dist").mkdir(exist_ok=True)
with zipfile.ZipFile("dist/dba-ops-runbook.zip", "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr(".claude-plugin/plugin.json", json.dumps(manifest, indent=2) + "\n")
    z.write("SKILL.md", "skills/dba-ops-runbook/SKILL.md")
    z.write("README.md", "README.md")
    z.write("LICENSE", "LICENSE")
print(f"dist/dba-ops-runbook.zip (description {len(desc)}/1024 chars)")
PY
