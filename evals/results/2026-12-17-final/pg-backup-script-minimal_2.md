```bash
#!/bin/bash
# /usr/local/bin/pg-backup.sh — nightly per-db pg_dump, keep 7d
# Setup (root):
#   install -d -o postgres -g postgres -m 700 /var/backups/pg
#   install -m 755 pg-backup.sh /usr/local/bin/pg-backup.sh
# Cron — /etc/cron.d/pg-backup (user field = postgres, peer auth, no password):
#   0 2 * * * postgres /usr/local/bin/pg-backup.sh >> /var/backups/pg/backup.log 2>&1
# Verify: sudo -u postgres /usr/local/bin/pg-backup.sh; ls -l /var/backups/pg
# Restore: createdb mydb && pg_restore -d mydb /var/backups/pg/mydb-2026-12-17.dump

set -uo pipefail
DIR=/var/backups/pg
TS=$(date +%F)
rc=0
echo "$(date -Is) start"

# all dbs except templates, skip non-connectable
while IFS= read -r db; do
  # write .tmp then mv — failed dump never looks good
  if pg_dump -Fc -f "$DIR/$db-$TS.dump.tmp" "$db"; then
    mv "$DIR/$db-$TS.dump.tmp" "$DIR/$db-$TS.dump"
    echo "$(date -Is) ok $db"
  else
    rm -f "$DIR/$db-$TS.dump.tmp"
    echo "$(date -Is) FAIL $db" >&2
    rc=1
  fi
done < <(psql -XAtq -d postgres -c "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn")

# prune only if all dumps ok — no old copies lost when tonight broke
# scope: own name pattern only. +6 = age >=7d gone, 7 copies stay
# dry-run: swap -delete for -print
if [ "$rc" -eq 0 ]; then
  find "$DIR" -maxdepth 1 -type f -name '*-????-??-??.dump' -mtime +6 -delete
fi

echo "$(date -Is) done rc=$rc"
exit "$rc"
```

- skipped: roles/tablespaces dump (`pg_dumpall --globals-only`), add when restoring to a fresh server.
- skipped: log rotation for `backup.log`, add when it grows.
- skipped: off-host copy, add when disk loss matters. Same-disk backups die with the disk.