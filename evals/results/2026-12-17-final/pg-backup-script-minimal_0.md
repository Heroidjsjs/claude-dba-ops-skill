```bash
#!/bin/bash
# /usr/local/bin/pg_backup_all.sh — chmod 755, owner root
# setup: install -d -o postgres -g postgres -m 700 /var/backups/pg
# cron (postgres user, `sudo crontab -u postgres -e`), 02:00 nightly:
# 0 2 * * * /usr/local/bin/pg_backup_all.sh >> /var/log/pg_backup.log 2>&1
#   (log file: touch /var/log/pg_backup.log; chown postgres /var/log/pg_backup.log)
# verify: sudo -u postgres /usr/local/bin/pg_backup_all.sh; ls -l /var/backups/pg
# restore: pg_restore -d NEWDB --clean --if-exists /var/backups/pg/DB_DATE.dump
# restore roles first: psql -f /var/backups/pg/globals_DATE.sql postgres
# prune dry-run: swap `-delete` for `-print`
set -uo pipefail

DIR=/var/backups/pg
DATE=$(date +%F)
FAIL=0
echo "$(date '+%F %T') backup start"

# globals = roles, tablespaces. pg_dump skips them
if pg_dumpall --globals-only > "$DIR/globals_$DATE.sql.tmp"; then
  mv "$DIR/globals_$DATE.sql.tmp" "$DIR/globals_$DATE.sql"
else
  rm -f "$DIR/globals_$DATE.sql.tmp"; FAIL=1
fi

# all non-template dbs that accept connections
for DB in $(psql -d postgres -Atc "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn"); do
  # .tmp then mv — failed dump never looks like good backup
  if pg_dump -Fc -f "$DIR/${DB}_$DATE.dump.tmp" "$DB"; then
    mv "$DIR/${DB}_$DATE.dump.tmp" "$DIR/${DB}_$DATE.dump"
    echo "ok $DB"
  else
    rm -f "$DIR/${DB}_$DATE.dump.tmp"; FAIL=1
    echo "FAIL $DB"
  fi
done

# prune only if all ok — failed night must not eat last good backups
# scope: own name patterns only, 7 days
if [ "$FAIL" -eq 0 ]; then
  find "$DIR" -maxdepth 1 -type f \( -name '*.dump' -o -name 'globals_*.sql' \) -mtime +6 -delete
else
  echo "$(date '+%F %T') errors — prune skipped"
fi

echo "$(date '+%F %T') backup done fail=$FAIL"
exit "$FAIL"
```

skipped: failure alerting, add when cron mail or monitoring is wired.
skipped: offsite copy, add when the same disk can't be the only copy.
skipped: lock against overlapping runs, add when dumps near 24h.