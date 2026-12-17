```bash
#!/bin/bash
# /usr/local/bin/pg-backup.sh — chmod 755. Run as postgres (peer auth, no password).
# Setup: install -d -o postgres -g postgres -m 700 /var/backups/pg
# Cron (sudo -u postgres crontab -e), 02:15 nightly:
#   15 2 * * * /usr/local/bin/pg-backup.sh >> /var/backups/pg/backup.log 2>&1
# Verify: sudo -u postgres /usr/local/bin/pg-backup.sh; ls -l /var/backups/pg; pg_restore -l /var/backups/pg/<db>.<date>.dump | head
# Restore: createdb <db>; pg_restore -d <db> /var/backups/pg/<db>.<date>.dump
# Prune dry-run: swap -delete → -print

set -uo pipefail
D=/var/backups/pg
TS=$(date +%F)
fail=0
echo "$(date -Is) start"

# roles/tablespaces — pg_dump skips them
if pg_dumpall --globals-only -f "$D/globals.$TS.sql.tmp"; then
  mv "$D/globals.$TS.sql.tmp" "$D/globals.$TS.sql"
else
  rm -f "$D/globals.$TS.sql.tmp"; fail=1
fi

# every connectable non-template db; custom format = compressed, pg_restore-able
while read -r db; do
  if pg_dump -Fc -f "$D/$db.$TS.dump.tmp" "$db"; then
    mv "$D/$db.$TS.dump.tmp" "$D/$db.$TS.dump"   # .tmp→mv: failed dump never looks good
    echo "$(date -Is) ok $db"
  else
    rm -f "$D/$db.$TS.dump.tmp"; fail=1
    echo "$(date -Is) FAIL $db"
  fi
done < <(psql -XAtq -d postgres -c "SELECT datname FROM pg_database WHERE datallowconn AND NOT datistemplate")

# prune only if tonight all ok — failed night must not eat last good backups
# scope: this job's files only (*.dump, *.sql in top dir)
if [ "$fail" -eq 0 ]; then
  find "$D" -maxdepth 1 -type f \( -name '*.dump' -o -name '*.sql' \) -mtime +7 -delete
fi

echo "$(date -Is) done fail=$fail"
exit "$fail"
```

skipped: failure alerting, add when nobody reads `backup.log` (cron `MAILTO` or a healthcheck ping).
skipped: off-host copy, add when `/var/backups` shares a disk with the data directory.
skipped: lock against overlapping runs, add when dumps approach 24h.