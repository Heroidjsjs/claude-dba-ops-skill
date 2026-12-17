```bash
#!/bin/bash
# /usr/local/bin/pg_backup.sh — nightly pg_dump all DBs, PG16, keep 7d
# setup (root): install -d -o postgres -g postgres -m 700 /var/backups/pg
#               chmod 755 /usr/local/bin/pg_backup.sh
# cron (crontab -u postgres -e), 02:00 daily. Peer auth via socket, no password:
#   0 2 * * * /usr/local/bin/pg_backup.sh >> /var/backups/pg/backup.log 2>&1
# verify: sudo -u postgres /usr/local/bin/pg_backup.sh && ls -l /var/backups/pg
# restore DB: pg_restore -d <db> --clean --if-exists /var/backups/pg/<db>_<ts>.dump
# restore globals (roles, tablespaces): psql -f /var/backups/pg/globals_<ts>.sql postgres
# prune dry-run: swap -delete for -print

set -uo pipefail
D=/var/backups/pg
TS=$(date +%Y%m%d_%H%M%S)
FAIL=0

# fail path: drop half-written .tmp, never looks like good backup
trap 'rm -f "$D"/*.tmp' EXIT

echo "$(date '+%F %T') start"

# globals: roles + tablespaces, pg_dump skips them
pg_dumpall --globals-only > "$D/globals_$TS.sql.tmp" \
  && mv "$D/globals_$TS.sql.tmp" "$D/globals_$TS.sql" \
  || { echo "$(date '+%F %T') FAIL globals"; FAIL=1; }

# every connectable non-template DB; -Fc = compressed, pg_restore-able
for DB in $(psql -At -d postgres -c "SELECT datname FROM pg_database WHERE datallowconn AND NOT datistemplate"); do
  pg_dump -Fc -f "$D/${DB}_$TS.dump.tmp" "$DB" \
    && mv "$D/${DB}_$TS.dump.tmp" "$D/${DB}_$TS.dump" \
    && echo "$(date '+%F %T') ok $DB" \
    || { echo "$(date '+%F %T') FAIL $DB"; FAIL=1; }
done

# prune only if all ok — failed night must not eat last good backups
# scope: finished files of this job only. +6 = age >=7d, leaves 7 nights
if [ "$FAIL" -eq 0 ]; then
  find "$D" -maxdepth 1 -type f \( -name '*_[0-9]*_[0-9]*.dump' -o -name 'globals_*.sql' \) -mtime +6 -delete
fi

echo "$(date '+%F %T') done fail=$FAIL"
exit "$FAIL"
```

skipped: offsite copy, add when backups must survive host loss.
skipped: failure alert (mail/webhook), add when nobody reads backup.log.
skipped: lock against overlapping runs, add (`flock`) when a dump can exceed 24h.