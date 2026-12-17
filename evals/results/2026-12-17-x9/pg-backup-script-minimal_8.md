```bash
#!/bin/bash
# /usr/local/bin/pg_backup.sh — chmod 750, owner postgres
# setup: install -d -o postgres -g postgres -m 700 /var/backups/pg
# cron (crontab -u postgres -e) — peer auth as postgres, no password:
# 0 2 * * * /usr/local/bin/pg_backup.sh >> /var/backups/pg/backup.log 2>&1
# verify: pg_restore -l /var/backups/pg/<db>.<date>.dump | head
# restore: createdb <db>_r && pg_restore -d <db>_r /var/backups/pg/<db>.<date>.dump
set -uo pipefail
D=/var/backups/pg
TS=$(date +%F)
rc=0
echo "$(date '+%F %T') start"

# db list first. psql fail → exit, no prune
dbs=$(psql -XAtq -d postgres -c "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn") || { echo "psql list failed"; exit 1; }

while IFS= read -r db; do
  # .tmp then mv — failed dump never looks like good backup
  if pg_dump -Fc -f "$D/$db.$TS.dump.tmp" "$db"; then
    mv "$D/$db.$TS.dump.tmp" "$D/$db.$TS.dump"
    echo "ok $db"
  else
    rm -f "$D/$db.$TS.dump.tmp"
    echo "FAIL $db"
    rc=1
  fi
done <<< "$dbs"

# prune only if all dumps ok. scope: *.dump in $D. +6 = age >=7d. dry-run: -delete → -print
[ $rc -eq 0 ] && find "$D" -maxdepth 1 -type f -name '*.dump' -mtime +6 -delete
echo "$(date '+%F %T') done rc=$rc"
exit $rc
```

skipped: `pg_dumpall --globals-only` (roles/tablespaces), add when restoring to a fresh server.
skipped: log rotation for `backup.log`, add when it grows (~1 KB/night now).
skipped: offsite copy, add when the same disk failing is unacceptable.