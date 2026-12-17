```bash
#!/bin/bash
# /usr/local/bin/pg_backup.sh — run as postgres (peer auth, no password)
# setup: install -d -o postgres -g postgres -m 700 /var/backups/pg
#        chmod 755 /usr/local/bin/pg_backup.sh
# cron (sudo -u postgres crontab -e):
#   0 2 * * * /usr/local/bin/pg_backup.sh >> /var/backups/pg/backup.log 2>&1
# test: sudo -u postgres /usr/local/bin/pg_backup.sh; ls -l /var/backups/pg
# restore: createdb mydb && pg_restore -d mydb /var/backups/pg/mydb-2026-12-17.dump
# prune dry-run: change -delete to -print

set -uo pipefail
DIR=/var/backups/pg
TS=$(date +%F)
rc=0

echo "$(date '+%F %T') start"

# skip templates + datallowconn=false (template0)
dbs=$(psql -XAtq -d postgres -c "SELECT datname FROM pg_database WHERE datallowconn AND NOT datistemplate") || { echo "psql failed"; exit 1; }

while IFS= read -r db; do
  tmp="$DIR/$db-$TS.dump.tmp"
  # .tmp then mv — failed dump never looks like good backup
  if pg_dump -Fc -f "$tmp" "$db"; then
    mv "$tmp" "$DIR/$db-$TS.dump"
    echo "ok $db"
  else
    rm -f "$tmp"
    echo "FAIL $db"
    rc=1
  fi
done <<< "$dbs"

# prune only if all dumps ok — never age out good backups while new ones fail
# scope: *.dump in $DIR only; +6 = keep 7 days
[ "$rc" -eq 0 ] && find "$DIR" -maxdepth 1 -type f -name '*.dump' -mtime +6 -delete

echo "$(date '+%F %T') done rc=$rc"
exit "$rc"
```

skipped: roles/globals dump (`pg_dumpall --globals-only`), add when restoring to fresh server.
skipped: backup.log rotation, add when log grows (logrotate).
skipped: failure alert, add when nobody reads log (cron `MAILTO` or healthcheck ping).