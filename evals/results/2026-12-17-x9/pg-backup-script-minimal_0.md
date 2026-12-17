```bash
#!/bin/bash
# /usr/local/bin/pg-backup.sh — run as postgres user (peer auth, no password)
# Setup: install -d -o postgres -g postgres -m 700 /var/backups/pg
#        chmod 755 /usr/local/bin/pg-backup.sh
# Cron (sudo -u postgres crontab -e):
#   0 2 * * * /usr/local/bin/pg-backup.sh >> /var/backups/pg/backup.log 2>&1
# Verify: sudo -u postgres /usr/local/bin/pg-backup.sh; ls -l /var/backups/pg
# Restore: pg_restore -d NEWDB /var/backups/pg/DB_STAMP.dump
#          roles: psql -f /var/backups/pg/globals_STAMP.sql postgres
# Prune dry-run: swap -delete for -print
# Ceiling: same-host backups, no offsite copy. Add rsync/S3 push for real DR.
set -uo pipefail
D=/var/backups/pg
TS=$(date +%Y%m%d_%H%M%S)
FAIL=0
echo "$(date -Is) start"

# Dump roles/tablespaces — pg_dump skips them
pg_dumpall --globals-only > "$D/globals_$TS.sql.tmp" \
  && mv "$D/globals_$TS.sql.tmp" "$D/globals_$TS.sql" \
  || { rm -f "$D/globals_$TS.sql.tmp"; FAIL=1; echo "FAIL globals"; }

# Every connectable non-template db
for db in $(psql -XAtc "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn"); do
  # .tmp then mv — failed dump never looks good
  if pg_dump -Fc -f "$D/${db}_$TS.dump.tmp" "$db"; then
    mv "$D/${db}_$TS.dump.tmp" "$D/${db}_$TS.dump"
    echo "ok $db"
  else
    rm -f "$D/${db}_$TS.dump.tmp"
    FAIL=1; echo "FAIL $db"
  fi
done

# Prune only if all ok — bad night must not erode good backups
# Scope: own name patterns only. +6 = keep 7 days (ages 0-6).
if [ "$FAIL" -eq 0 ]; then
  find "$D" -maxdepth 1 -type f \( -name '*_????????_??????.dump' -o -name 'globals_????????_??????.sql' \) -mtime +6 -delete
fi

echo "$(date -Is) done fail=$FAIL"
exit "$FAIL"
```

skipped: log rotation for backup.log, add when it grows.
skipped: offsite copy, add when host loss matters.
skipped: parallel dumps (`-Fd -j`), add when dumps exceed the window.