```bash
#!/bin/bash
# /usr/local/bin/pg-backup.sh — chmod 755, owner root
# setup: install -d -o postgres -g postgres -m 700 /var/backups/pg
# cron (sudo -u postgres crontab -e) — postgres user = peer auth, no password:
#   0 2 * * * /usr/local/bin/pg-backup.sh >> /var/backups/pg/backup.log 2>&1
# verify: sudo -u postgres /usr/local/bin/pg-backup.sh && ls -l /var/backups/pg
# restore: createdb mydb && pg_restore -d mydb /var/backups/pg/mydb_2026-12-17.dump
# roles/tablespaces restore: psql -f /var/backups/pg/globals_2026-12-17.sql postgres
# prune dry-run: swap -delete for -print in find below

set -uo pipefail
umask 077
D=/var/backups/pg
TS=$(date +%F)
fail=0

echo "$(date '+%F %T') start"

# list dbs first — psql fail must abort, not look like "no dbs"
dbs=$(psql -X -Atc "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn" postgres) \
  || { echo "$(date '+%F %T') FAIL list dbs"; exit 1; }

# roles + tablespaces — pg_dump skips them
if pg_dumpall --globals-only -f "$D/globals_$TS.sql.tmp"; then
  mv "$D/globals_$TS.sql.tmp" "$D/globals_$TS.sql"
else
  rm -f "$D/globals_$TS.sql.tmp"; fail=1; echo "$(date '+%F %T') FAIL globals"
fi

# .tmp then mv — failed dump never looks like good backup
while read -r db; do
  if pg_dump -Fc -f "$D/${db}_$TS.dump.tmp" "$db"; then
    mv "$D/${db}_$TS.dump.tmp" "$D/${db}_$TS.dump"
    echo "$(date '+%F %T') ok $db"
  else
    rm -f "$D/${db}_$TS.dump.tmp"; fail=1; echo "$(date '+%F %T') FAIL $db"
  fi
done <<< "$dbs"

# prune only if all ok — never delete old good backups while new ones failing
# scoped to own filename pattern; -mtime +6 = keeps ~7 days
if [ "$fail" -eq 0 ]; then
  find "$D" -maxdepth 1 -type f \( -name '*_????-??-??.dump' -o -name 'globals_????-??-??.sql' \) -mtime +6 -delete
fi

echo "$(date '+%F %T') done fail=$fail"
exit "$fail"
```

skipped: offsite copy, add when same-host disk loss matters
skipped: failure alerting, add when nobody reads backup.log (cron `MAILTO` or healthcheck ping)
skipped: log rotation for backup.log, add when it grows (logrotate stanza)