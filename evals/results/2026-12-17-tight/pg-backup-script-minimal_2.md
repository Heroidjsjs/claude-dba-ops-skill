```bash
#!/bin/bash
# /usr/local/bin/pg_backup_all.sh — chmod 755, run as postgres
# Setup once: install -d -o postgres -g postgres -m 700 /var/backups/pg
# Cron: /etc/cron.d/pg_backup_all (user field = postgres):
#   0 2 * * * postgres /usr/local/bin/pg_backup_all.sh >> /var/log/pg_backup_all.log 2>&1
# Verify: sudo -u postgres /usr/local/bin/pg_backup_all.sh && ls -l /var/backups/pg
# Restore: pg_restore -d <db> --clean --if-exists /var/backups/pg/<db>_<stamp>.dump
# Ceiling: same disk as server, no offsite. Copy off-host for real DR.

set -u
DIR=/var/backups/pg
STAMP=$(date +%Y%m%d_%H%M%S)
FAIL=0

echo "$(date -Is) start"

# list non-template DBs that accept connections
DBS=$(psql -XAtq -d postgres -c "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn") || { echo "$(date -Is) db list failed"; exit 1; }

for DB in $DBS; do
  # write .tmp then mv — failed dump never looks like good backup
  if pg_dump -Fc -f "$DIR/${DB}_${STAMP}.dump.tmp" "$DB"; then
    mv "$DIR/${DB}_${STAMP}.dump.tmp" "$DIR/${DB}_${STAMP}.dump"
    echo "$(date -Is) ok $DB"
  else
    rm -f "$DIR/${DB}_${STAMP}.dump.tmp"
    echo "$(date -Is) FAIL $DB"
    FAIL=1
  fi
done

# prune only if all dumps ok — never shrink old backups on a bad night
# scoped to *.dump in $DIR; +6 = keep 7 days. dry-run: -delete → -print
if [ "$FAIL" -eq 0 ]; then
  find "$DIR" -maxdepth 1 -name '*.dump' -mtime +6 -delete
fi

echo "$(date -Is) done fail=$FAIL"
exit "$FAIL"
```

skipped: roles/tablespaces (`pg_dumpall --globals-only`), add when restoring to a fresh server.
skipped: failure alerting, add when nobody reads the log (cron mail or healthcheck ping).
skipped: lock against overlapping runs, add when dumps approach 24h.