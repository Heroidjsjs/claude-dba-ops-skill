```bash
#!/bin/bash
# /usr/local/bin/pg_nightly_backup.sh — chmod 750, owner postgres
# Setup: install -d -o postgres -g postgres -m 700 /var/backups/pg
# Cron (crontab -u postgres -e), 02:00 daily:
#   0 2 * * * /usr/local/bin/pg_nightly_backup.sh >> /var/log/pg_backup.log 2>&1
#   (log file: touch + chown postgres first)
# Run as postgres only. Peer auth over local socket, no password.
# Verify: sudo -u postgres /usr/local/bin/pg_nightly_backup.sh; ls -l /var/backups/pg
#         pg_restore -l /var/backups/pg/<db>_<date>.dump | head
# Restore: sudo -u postgres gunzip -c globals_<date>.sql.gz | psql -d postgres   # roles first
#          createdb <db>; pg_restore -d <db> <db>_<date>.dump
# Ceiling: single node, sequential dumps, no lock beyond pg_dump snapshot. Bigger: pg_basebackup + WAL archiving.

set -euo pipefail
umask 077

D=/var/backups/pg
T=$(date +%F)
fail=0

[ "$(id -un)" = postgres ] || { echo "$(date -Is) must run as postgres" >&2; exit 1; }
echo "$(date -Is) backup start"

# tmp leftovers from crashed run → removed. Pattern scoped to own files.
find "$D" -maxdepth 1 -name '*.tmp' -delete

# globals: roles + tablespaces. pg_dump skips these; restore needs them.
if pg_dumpall --globals-only | gzip > "$D/globals_$T.sql.gz.tmp"; then
  mv "$D/globals_$T.sql.gz.tmp" "$D/globals_$T.sql.gz"
else
  echo "$(date -Is) FAIL globals" >&2; fail=1
fi

# every connectable non-template db
for db in $(psql -XAtd postgres -c "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn"); do
  if pg_dump -Fc -f "$D/${db}_$T.dump.tmp" "$db"; then
    mv "$D/${db}_$T.dump.tmp" "$D/${db}_$T.dump"
    echo "$(date -Is) ok $db"
  else
    rm -f "$D/${db}_$T.dump.tmp"
    echo "$(date -Is) FAIL $db" >&2; fail=1
  fi
done

# prune only if all ok → failed night never eats good old backups
# dry-run: -delete → -print
if [ "$fail" -eq 0 ]; then
  find "$D" -maxdepth 1 -type f \( -name '*_????-??-??.dump' -o -name 'globals_????-??-??.sql.gz' \) -mtime +7 -delete
fi

echo "$(date -Is) backup done fail=$fail"
exit "$fail"
```

skipped: offsite copy, add when same-disk loss matters.
skipped: failure alerting, add when nobody reads `/var/log/pg_backup.log` (cron exit code is non-zero on fail).
skipped: logrotate for `/var/log/pg_backup.log`, add when it grows.