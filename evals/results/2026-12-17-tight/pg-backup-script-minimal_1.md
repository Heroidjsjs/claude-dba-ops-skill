```bash
#!/bin/bash
# /usr/local/bin/pg-backup.sh — run as postgres user, peer auth, no password
# setup: install -d -o postgres -g postgres -m 700 /var/backups/pg
#        chmod 755 /usr/local/bin/pg-backup.sh
# cron (sudo -u postgres crontab -e):
#   0 2 * * * /usr/local/bin/pg-backup.sh >> /var/backups/pg/backup.log 2>&1
# verify: sudo -u postgres /usr/local/bin/pg-backup.sh && ls -l /var/backups/pg
# restore: pg_restore -d <db> --clean --if-exists /var/backups/pg/<file>.dump
#          globals: psql -f /var/backups/pg/globals_<stamp>.sql postgres
# ceiling: pg_dump per db = logical, single node, no PITR. need PITR → pg_basebackup + WAL archive.

set -uo pipefail
DIR=/var/backups/pg
STAMP=$(date +%Y%m%d_%H%M%S)
FAIL=0
echo "$(date '+%F %T') start"

# globals (roles, tablespaces) — pg_dump skips them
if pg_dumpall --globals-only > "$DIR/globals_$STAMP.sql.tmp"; then
  mv "$DIR/globals_$STAMP.sql.tmp" "$DIR/globals_$STAMP.sql"
else
  rm -f "$DIR/globals_$STAMP.sql.tmp"; FAIL=1; echo "FAIL globals"
fi

# every connectable non-template db
while read -r DB; do
  [ -z "$DB" ] && continue
  # .tmp then mv — failed dump never looks good
  if pg_dump -Fc -f "$DIR/${DB}_$STAMP.dump.tmp" "$DB"; then
    mv "$DIR/${DB}_$STAMP.dump.tmp" "$DIR/${DB}_$STAMP.dump"
    echo "ok $DB"
  else
    rm -f "$DIR/${DB}_$STAMP.dump.tmp"; FAIL=1; echo "FAIL $DB"
  fi
done < <(psql -XAtq -d postgres -c "SELECT datname FROM pg_database WHERE datallowconn AND NOT datistemplate")

# prune only if all ok — failed night must not eat last good backups
# only own files: *.dump, globals_*.sql. +6 = age >=7d. dry-run: -delete → -print
if [ "$FAIL" -eq 0 ]; then
  find "$DIR" -maxdepth 1 -type f \( -name '*_*.dump' -o -name 'globals_*.sql' \) -mtime +6 -delete
else
  echo "prune skipped, failures"
fi

echo "$(date '+%F %T') done fail=$FAIL"
exit "$FAIL"
```

skipped: log rotation for backup.log, add when it grows (logrotate on `/var/backups/pg/backup.log`)
skipped: failure alerting, add when unattended (cron `MAILTO=` or monitor exit code)
skipped: offsite copy, add when same-disk loss unacceptable (rsync/rclone after prune)