```bash
#!/bin/bash
# /usr/local/bin/pg-backup.sh — chmod 755, run as postgres (peer auth, no password)
# setup (root): install -d -o postgres -g postgres -m 700 /var/backups/pg
# cron (crontab -u postgres -e):
#   0 2 * * * /usr/local/bin/pg-backup.sh >> /var/backups/pg/backup.log 2>&1
# verify: sudo -u postgres /usr/local/bin/pg-backup.sh; ls -l /var/backups/pg
# restore db: sudo -u postgres pg_restore -C -d postgres /var/backups/pg/mydb-2026-12-17.dump
# restore roles/tablespaces first: sudo -u postgres psql -f /var/backups/pg/globals-2026-12-17.sql postgres
# ceiling: logical dump, no PITR, same disk as server. Upgrade: pgBackRest/WAL archiving + offsite copy.
set -uo pipefail
D=/var/backups/pg
T=$(date +%F)
fail=0
echo "$(date '+%F %T') start"

# globals: roles, tablespaces — pg_dump skips them
if pg_dumpall --globals-only -f "$D/globals-$T.sql.tmp"; then
  mv "$D/globals-$T.sql.tmp" "$D/globals-$T.sql"
else
  rm -f "$D/globals-$T.sql.tmp"; fail=1; echo "FAIL globals"
fi

# every connectable non-template db, custom format (compressed)
for db in $(psql -XAtd postgres -c "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn"); do
  if pg_dump -Fc -f "$D/$db-$T.dump.tmp" "$db"; then
    mv "$D/$db-$T.dump.tmp" "$D/$db-$T.dump"
    echo "ok $db"
  else
    rm -f "$D/$db-$T.dump.tmp"; fail=1; echo "FAIL $db"
  fi
done

# purge only if all ok — failed night keeps old backups
# dry-run: -delete -> -print. +6 = keeps 7 daily sets
if [ "$fail" -eq 0 ]; then
  find "$D" -maxdepth 1 -type f \( -name '*-????-??-??.dump' -o -name 'globals-????-??-??.sql' \) -mtime +6 -delete
fi

echo "$(date '+%F %T') done fail=$fail"
exit "$fail"
```

skipped: log rotation for backup.log, add when it grows.
skipped: failure alerting, add when cron mail or monitoring exists.
skipped: restore-test job, add when backups become critical.