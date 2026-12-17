```bash
#!/bin/bash
# /usr/local/bin/pg_backup.sh — run as postgres (peer auth, local socket)
# Setup (root): install -d -m 700 -o postgres -g postgres /var/backups/pg
#               install -m 755 pg_backup.sh /usr/local/bin/pg_backup.sh
# Cron (crontab -u postgres -e), 02:00 nightly:
#   0 2 * * * /usr/local/bin/pg_backup.sh >> /var/backups/pg/backup.log 2>&1
# Test now: sudo -u postgres /usr/local/bin/pg_backup.sh
# Verify: sudo -u postgres pg_restore -l /var/backups/pg/<db>_<date>.dump | head
# Restore db: createdb newdb && pg_restore -d newdb /var/backups/pg/<db>_<date>.dump
# Restore roles: psql -f /var/backups/pg/globals_<date>.sql postgres
# Dry-run prune: swap -delete for -print

set -uo pipefail
D=/var/backups/pg
TS=$(date +%F)
RC=0
echo "$(date '+%F %T') start"

# globals = roles + tablespaces; pg_dump skips them, restore needs them
if pg_dumpall --globals-only > "$D/globals_$TS.sql.tmp"; then
  mv "$D/globals_$TS.sql.tmp" "$D/globals_$TS.sql"
else
  rm -f "$D/globals_$TS.sql.tmp"; RC=1; echo "FAIL globals"
fi

# all connectable non-template dbs, incl postgres
for DB in $(psql -d postgres -Atc "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn"); do
  # .tmp then mv — failed dump never looks good
  if pg_dump -Fc -f "$D/${DB}_$TS.dump.tmp" "$DB"; then
    mv "$D/${DB}_$TS.dump.tmp" "$D/${DB}_$TS.dump"
    echo "ok $DB"
  else
    rm -f "$D/${DB}_$TS.dump.tmp"; RC=1; echo "FAIL $DB"
  fi
done

# prune only if all ok — failed night must not eat last good backups
# scope: own name patterns only; backup.log untouched
if [ "$RC" -eq 0 ]; then
  find "$D" -maxdepth 1 -type f \( -name '*_20??-??-??.dump' -o -name 'globals_20??-??-??.sql' \) -mtime +6 -delete
fi

echo "$(date '+%F %T') done rc=$RC"
exit "$RC"
```

skipped: flock, add if runs can overlap.
skipped: offsite copy, add when host loss matters.
skipped: backup.log rotation, add logrotate when it grows.