```bash
#!/bin/bash
# /usr/local/bin/pg_backup.sh — nightly pg_dump every DB, keep 7d. Runs as postgres (peer auth).
# Setup (root):
#   install -d -o postgres -g postgres -m 700 /var/backups/pg
#   install -o root -g root -m 755 pg_backup.sh /usr/local/bin/pg_backup.sh
#   echo '30 1 * * * postgres /usr/local/bin/pg_backup.sh >> /var/backups/pg/pg_backup.log 2>&1' > /etc/cron.d/pg_backup
# Verify: pg_restore -l /var/backups/pg/mydb_2026-12-09.dump >/dev/null && echo OK
# Restore, globals first:
#   psql -d postgres -f /var/backups/pg/globals_2026-12-09.sql
#   pg_restore -C -d postgres /var/backups/pg/mydb_2026-12-09.dump   # -C recreates DB named in dump
[ "$(id -un)" = postgres ] || { echo "run as postgres" >&2; exit 1; }
set -euo pipefail
umask 077
cd /var/backups/pg
ts=$(date +%F)
echo "$(date -Is) start"

# Roles/tablespaces — pg_dump skips them
pg_dumpall --globals-only > "globals_$ts.sql.tmp"
mv "globals_$ts.sql.tmp" "globals_$ts.sql"

# List into var, not <(psql): psql failure must abort via set -e, else prune runs on zero dumps
dbs=$(psql -AtX -c "SELECT datname FROM pg_database WHERE datallowconn AND NOT datistemplate")

fail=0
while IFS= read -r db; do
  # .tmp → mv: half-written dump never looks valid
  if pg_dump -Fc -f "${db}_$ts.dump.tmp" -d "$db"; then
    mv "${db}_$ts.dump.tmp" "${db}_$ts.dump"
  else
    echo "$(date -Is) FAIL $db" >&2
    rm -f "${db}_$ts.dump.tmp"
    fail=1
  fi
done <<< "$dbs"

# Prune only after clean run, only own files. -mtime +6 → never fewer than 7 nightly sets
if [ "$fail" -eq 0 ]; then
  find /var/backups/pg -maxdepth 1 -type f \( -name '*.dump' -o -name 'globals_*.sql' \) -mtime +6 -delete
fi
echo "$(date -Is) end fail=$fail"
exit "$fail"
```

skipped: offsite copy, add when losing this disk must not lose backups.
skipped: PITR (WAL archiving / pgBackRest), add when RPO < 24h.
skipped: logrotate for pg_backup.log, add when it grows noticeable (~3 lines/DB/night).
