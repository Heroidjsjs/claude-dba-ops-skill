```bash
#!/bin/bash
# /usr/local/bin/pg_backup.sh — nightly pg_dump all dbs, keep 7d
# Assume Debian/Ubuntu PG16 bins. RHEL: /usr/pgsql-16/bin
# Setup (root):
#   install -d -o postgres -g postgres -m 700 /var/backups/pg
#   install -m 755 pg_backup.sh /usr/local/bin/pg_backup.sh
# Cron — `sudo -u postgres crontab -e` (peer auth, no password):
#   0 2 * * * /usr/bin/flock -n /var/backups/pg/.lock /usr/local/bin/pg_backup.sh >> /var/backups/pg/backup.log 2>&1
# Verify: sudo -u postgres /usr/local/bin/pg_backup.sh && ls -l /var/backups/pg
# Restore: pg_restore -d <db> --clean --if-exists /var/backups/pg/<db>_<stamp>.dump
# Roles: psql -f /var/backups/pg/globals_<stamp>.sql postgres

set -uo pipefail
export PATH=/usr/lib/postgresql/16/bin:/usr/bin:/bin
DIR=/var/backups/pg
STAMP=$(date +%Y%m%d_%H%M%S)
FAIL=0

echo "$(date -Is) start"

# Not postgres user → peer auth fail. Bail early.
[ "$(id -un)" = postgres ] || { echo "run as postgres" >&2; exit 1; }

# Roles/tablespaces live outside per-db dumps. Globals only.
if pg_dumpall --globals-only > "$DIR/globals_$STAMP.sql.tmp"; then
  mv "$DIR/globals_$STAMP.sql.tmp" "$DIR/globals_$STAMP.sql"
else
  rm -f "$DIR/globals_$STAMP.sql.tmp"; FAIL=1; echo "FAIL globals" >&2
fi

# Skip templates, skip dbs refusing connections.
DBS=$(psql -XAtq -d postgres -c "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn") \
  || { echo "cannot list dbs" >&2; exit 1; }

for db in $DBS; do
  # .tmp then mv — failed dump never looks like good backup
  if pg_dump -Fc -d "$db" -f "$DIR/${db}_$STAMP.dump.tmp"; then
    mv "$DIR/${db}_$STAMP.dump.tmp" "$DIR/${db}_$STAMP.dump"
    echo "ok $db"
  else
    rm -f "$DIR/${db}_$STAMP.dump.tmp"; FAIL=1; echo "FAIL $db" >&2
  fi
done

# Prune only if every dump ok — else keep old ones, no data loss.
# Scope: own name patterns only. 10080 min = 7d. Dry-run: -delete → -print
if [ "$FAIL" -eq 0 ]; then
  find "$DIR" -maxdepth 1 -type f \( -name '*_[0-9]*_[0-9]*.dump' -o -name 'globals_*.sql' \) \
    -mmin +10080 -delete
fi

echo "$(date -Is) done fail=$FAIL"
exit "$FAIL"
```

skipped: log rotation for backup.log, add when it grows (logrotate drop-in).
skipped: failure alerting, add when cron mail or monitoring exists (cron `MAILTO` on nonzero exit).
skipped: offsite copy, add when the same disk failing is unacceptable (rsync/rclone after the prune).