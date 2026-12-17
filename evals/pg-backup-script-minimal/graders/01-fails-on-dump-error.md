---
type: llm
focus: trace
weight: 1
---

The script stops or reports failure when a pg_dump fails (set -euo pipefail or an explicit check) and does not prune old backups after a failed run.
