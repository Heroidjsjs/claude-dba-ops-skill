```bash
#!/bin/bash
# /usr/local/bin/pg_backup.sh — run as postgres (peer auth, no password)
# setup: install -d -o postgres -g postgres -m 700 /var/backups/pg
#        chmod 755 /usr/local/bin/pg_backup.sh
# cron (crontab -u postgres -e):
# 0 2 * * * /usr/local/bin/pg_backup.sh >> /var/backups/pg/backup.log 2>&1
# verify: pg_restore -l /var/backups/pg/<db>.<date>.dump | head
# restore: createdb <db>; pg_restore -d <db> /var/backups/pg/<db>.<date>.dump
# restore roles first: psql -f /var/backups/pg/globals.<date>.sql postgres
# dry-run prune: swap -delete for -print
set -euo pipefail
D=/var/backups/pg
TS=$(date +%F)
fail=0
echo "$(date -Is) start"

# globals = roles+tablespaces. pg_dump skip them
if pg_dumpall --globals-only -f "$D/globals.$TS.sql.tmp"; then
  mv "$D/globals.$TS.sql.tmp" "$D/globals.$TS.sql"
else
  rm -f "$D/globals.$TS.sql.tmp"; fail=1
fi

# every non-template db that accepts connections
while IFS= read -r db; do
  # .tmp then mv — failed dump never looks good
  if pg_dump -Fc -f "$D/$db.$TS.dump.tmp" "$db"; then
    mv "$D/$db.$TS.dump.tmp" "$D/$db.$TS.dump"
    echo "$(date -Is) ok $db"
  else
    rm -f "$D/$db.$TS.dump.tmp"; fail=1
    echo "$(date -Is) FAIL $db"
  fi
done < <(psql -XAtc "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn" postgres)

# prune only if all dumps ok — never shrink good set after bad night
# scope: own name patterns, top dir only. +6 = keep 7 days
if [ "$fail" = 0 ]; then
  find "$D" -maxdepth 1 -type f \( -name '*.dump' -o -name 'globals.*.sql' \) -mtime +6 -delete
fi
echo "$(date -Is) done fail=$fail"
exit "$fail"
```

skipped: failure alerting, add when no one reads backup.log (cron MAILTO or monitor exit code)
skipped: offsite copy, add when same-disk loss is unacceptable
skipped: lock against overlap, add when dumps near 24h runtime (`flock -n`)