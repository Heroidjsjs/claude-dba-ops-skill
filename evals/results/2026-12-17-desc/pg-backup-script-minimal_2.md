```bash
#!/bin/bash
# /usr/local/bin/pg_backup.sh — chmod 755. Run as postgres (peer auth, no password).
# Setup: install -d -o postgres -g postgres -m 700 /var/backups/pg
# Cron (sudo -u postgres crontab -e), 02:00 nightly:
#   0 2 * * * /usr/local/bin/pg_backup.sh >> /var/backups/pg/backup.log 2>&1
# Restore db:      pg_restore -d NAME --create /var/backups/pg/NAME_YYYYmmdd.dump  (connect to postgres db)
# Restore globals: psql -f /var/backups/pg/globals_YYYYmmdd.sql postgres  (roles first, then dbs)
# Verify: ls -l /var/backups/pg; pg_restore -l FILE >/dev/null
# Ceiling: same-host backup, no offsite. Lose disk, lose backups. Upgrade: rsync/S3 copy after run.

set -uo pipefail
D=/var/backups/pg
TS=$(date +%Y%m%d)
FAIL=0
echo "$(date -Is) start"

# roles + tablespaces — pg_dump skips these, restore needs them
if pg_dumpall --globals-only > "$D/globals_$TS.sql.tmp"; then
  mv "$D/globals_$TS.sql.tmp" "$D/globals_$TS.sql"
else
  rm -f "$D/globals_$TS.sql.tmp"; FAIL=1; echo "FAIL globals"
fi

# every connectable non-template db; psql fail = abort, no silent empty list
DBS=$(psql -X -Atq -d postgres -c "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn") || { echo "FAIL list dbs"; exit 1; }

for db in $DBS; do
  # custom format, compressed; .tmp then mv — half-written never looks good
  if pg_dump -Fc -d "$db" -f "$D/${db}_$TS.dump.tmp"; then
    mv "$D/${db}_$TS.dump.tmp" "$D/${db}_$TS.dump"
    echo "ok $db"
  else
    rm -f "$D/${db}_$TS.dump.tmp"; FAIL=1; echo "FAIL $db"
  fi
done

# prune only if all ok — failing nights must not eat old good backups
# scope: finished *.dump + globals_*.sql in $D only. dry-run: -delete → -print
if [ "$FAIL" -eq 0 ]; then
  find "$D" -maxdepth 1 -type f \( -name '*.dump' -o -name 'globals_*.sql' \) -mtime +6 -delete
fi

echo "$(date -Is) done fail=$FAIL"
exit "$FAIL"
```

skipped: alerting, add when no one reads backup.log (cron MAILTO or healthcheck ping)
skipped: template1/template0 dump, add when custom objects live in template1
skipped: parallel `-Fd -j`, add when dumps exceed the backup window