```bash
#!/bin/bash
# /usr/local/bin/pg_backup.sh — chmod 755. Run as postgres (peer auth, no password).
# Setup: install -d -o postgres -g postgres -m 700 /var/backups/pg
# Cron (sudo -u postgres crontab -e), 02:00 nightly:
#   0 2 * * * /usr/local/bin/pg_backup.sh >> /var/log/pg_backup.log 2>&1
#   log file: touch /var/log/pg_backup.log; chown postgres /var/log/pg_backup.log
# Verify: sudo -u postgres /usr/local/bin/pg_backup.sh; ls -l /var/backups/pg
# Restore one db: pg_restore -d mydb --clean --if-exists /var/backups/pg/mydb.2026-12-17.dump
# Restore roles: psql -f /var/backups/pg/globals.2026-12-17.sql postgres
set -uo pipefail
D=/var/backups/pg
TS=$(date +%F)
fail=0
echo "$(date -Is) start"

# all non-template dbs, incl. postgres
for db in $(psql -XAtqc "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn" postgres); do
  # write .tmp then mv — failed dump never looks good
  if pg_dump -Fc -f "$D/$db.$TS.dump.tmp" "$db"; then
    mv "$D/$db.$TS.dump.tmp" "$D/$db.$TS.dump"
  else
    echo "$(date -Is) FAIL $db"; rm -f "$D/$db.$TS.dump.tmp"; fail=1
  fi
done

# roles + tablespaces — pg_dump skips them
if pg_dumpall --globals-only -f "$D/globals.$TS.sql.tmp"; then
  mv "$D/globals.$TS.sql.tmp" "$D/globals.$TS.sql"
else
  echo "$(date -Is) FAIL globals"; rm -f "$D/globals.$TS.sql.tmp"; fail=1
fi

# prune only if all dumps ok — keep old good copies on failure
# only own files: *.dump / globals.*.sql. dry-run: -delete → -print
if [ "$fail" -eq 0 ]; then
  find "$D" -maxdepth 1 -type f \( -name '*.dump' -o -name 'globals.*.sql' \) -mtime +6 -delete
fi

echo "$(date -Is) done fail=$fail"
exit "$fail"
```

skipped: offsite copy, add when same-disk backups aren't acceptable.
skipped: failure alerting, add when nobody reads the log (cron `MAILTO=` or a healthcheck ping).
skipped: parallel/directory-format dumps (`-Fd -j`), add when dumps exceed the backup window.