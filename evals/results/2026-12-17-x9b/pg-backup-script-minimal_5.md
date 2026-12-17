```bash
#!/bin/bash
# /usr/local/bin/pg_backup_nightly.sh
# Setup (root): install -d -o postgres -g postgres -m 750 /var/backups/pg
#               install -m 755 pg_backup_nightly.sh /usr/local/bin/
# Cron: /etc/cron.d/pg_backup — runs as postgres, peer auth via socket, no password.
# 30 2 * * * postgres /usr/local/bin/pg_backup_nightly.sh >> /var/backups/pg/backup.log 2>&1
# Verify: sudo -u postgres /usr/local/bin/pg_backup_nightly.sh; pg_restore -l /var/backups/pg/pg_<db>_<ts>.dump
# Restore: pg_restore -d <db> --clean --if-exists <file>.dump ; globals first: psql -f pg_globals_<ts>.sql postgres
# Ceiling: single host, same disk. Disk dies = backups die. Add rsync/S3 copy offsite.
set -uo pipefail
umask 077
D=/var/backups/pg
TS=$(date +%Y%m%d_%H%M%S)
FAIL=0
echo "$(date -Is) start"

# Globals (roles, tablespaces) — pg_dump skips them, restore needs them
if pg_dumpall --globals-only -f "$D/pg_globals_$TS.sql.tmp"; then
  mv "$D/pg_globals_$TS.sql.tmp" "$D/pg_globals_$TS.sql"
else
  echo "FAIL globals"; rm -f "$D/pg_globals_$TS.sql.tmp"; FAIL=1
fi

# Every non-template db accepting connections. Custom format = compressed, pg_restore-able.
for DB in $(psql -qAt -d postgres -c "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn"); do
  if pg_dump -Fc -f "$D/pg_${DB}_$TS.dump.tmp" "$DB"; then
    mv "$D/pg_${DB}_$TS.dump.tmp" "$D/pg_${DB}_$TS.dump"
    echo "$(date -Is) ok $DB"
  else
    echo "$(date -Is) FAIL $DB"; rm -f "$D/pg_${DB}_$TS.dump.tmp"; FAIL=1
  fi
done

# Prune only if all ok — failed night never shrinks good set. Own files only (dir + name pattern).
# +6 = keep 7 days. Dry-run: -delete -> -print
if [ "$FAIL" -eq 0 ]; then
  find "$D" -maxdepth 1 -type f \( -name 'pg_*.dump' -o -name 'pg_globals_*.sql' -o -name 'pg_*.tmp' \) -mtime +6 -delete
fi
echo "$(date -Is) done fail=$FAIL"
exit "$FAIL"
```

skipped: offsite copy, add when disk-loss matters
skipped: alerting, add when cron mail or monitoring is set; exit code is nonzero on any failure
skipped: per-db parallel dump (`-Fd -j`), add when dumps exceed the nightly window