```bash
#!/bin/bash
# /usr/local/bin/pg_backup.sh — chmod 755. run as postgres (peer auth, no password).
# setup: install -d -o postgres -g postgres -m 700 /var/backups/pg
# cron: crontab -u postgres -e
#   0 2 * * * /usr/local/bin/pg_backup.sh >> /var/backups/pg/backup.log 2>&1
# verify: sudo -u postgres /usr/local/bin/pg_backup.sh && ls -l /var/backups/pg
# restore: createdb newdb && pg_restore -d newdb /var/backups/pg/<db>_<ts>.dump
# retention dry-run: swap -delete -> -print in find lines
set -euo pipefail

dir=/var/backups/pg
ts=$(date +%F_%H%M)
fail=0

# list dbs. skip templates, skip datallowconn=false. psql fail -> set -e abort
dbs=$(psql -XAtq -d postgres -c "SELECT datname FROM pg_database WHERE datallowconn AND NOT datistemplate")

echo "$(date -Is) backup start"
while read -r db; do
  f="$dir/${db}_${ts}.dump"
  # write .tmp then mv — failed dump never looks good
  if pg_dump -Fc -d "$db" -f "$f.tmp"; then
    mv "$f.tmp" "$f"
    echo "$(date -Is) ok $db"
  else
    rm -f "$f.tmp"
    echo "$(date -Is) FAIL $db" >&2
    fail=1
  fi
done <<< "$dbs"

# prune only if all dumps ok — failed night never eats old good backups
# scope: *.dump in $dir only. +6 = age >=7d
if [ "$fail" -eq 0 ]; then
  find "$dir" -maxdepth 1 -type f -name '*.dump' -mtime +6 -delete
  find "$dir" -maxdepth 1 -type f -name '*.dump.tmp' -mtime +1 -delete
fi

echo "$(date -Is) backup done fail=$fail"
exit "$fail"
```

skipped: roles/tablespaces (`pg_dumpall --globals-only`), add when restoring to a fresh server.
skipped: log rotation for `backup.log`, add when it grows.
skipped: failure alert, add when cron mail or monitoring is wired. Exit code is non-zero on any failed dump.