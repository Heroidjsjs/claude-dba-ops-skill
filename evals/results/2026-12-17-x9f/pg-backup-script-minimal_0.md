```bash
#!/bin/bash
# /usr/local/bin/pg_nightly_backup.sh — run as postgres user (peer auth, no password)
# Setup once (root): install -d -o postgres -g postgres -m 700 /var/backups/pg
#                    chmod 755 /usr/local/bin/pg_nightly_backup.sh
# Cron (sudo -u postgres crontab -e), 02:00 daily, % escaped not needed here:
# 0 2 * * * /usr/local/bin/pg_nightly_backup.sh >> /var/backups/pg/backup.log 2>&1
# Verify: /usr/local/bin/pg_nightly_backup.sh; ls -l /var/backups/pg; pg_restore -l /var/backups/pg/<db>-<date>.dump | head
# Restore db: createdb <db>; pg_restore -d <db> /var/backups/pg/<db>-<date>.dump
# Restore roles first: psql -X -f /var/backups/pg/globals-<date>.sql postgres
set -uo pipefail
umask 077
D=/var/backups/pg
TS=$(date +%F)
FAIL=0
echo "$(date '+%F %T') backup start"

# globals = roles + tablespaces; pg_dump skips them, restore needs them
if pg_dumpall --globals-only -f "$D/globals-$TS.sql.tmp"; then
  mv "$D/globals-$TS.sql.tmp" "$D/globals-$TS.sql"
else
  rm -f "$D/globals-$TS.sql.tmp"; FAIL=1; echo "FAIL globals"
fi

# all connectable non-template dbs; custom format = compressed, pg_restore-able
while read -r db; do
  if pg_dump -Fc -f "$D/$db-$TS.dump.tmp" "$db"; then
    mv "$D/$db-$TS.dump.tmp" "$D/$db-$TS.dump"   # .tmp then mv — partial never looks good
    echo "ok $db"
  else
    rm -f "$D/$db-$TS.dump.tmp"; FAIL=1; echo "FAIL $db"
  fi
done < <(psql -XAtq -d postgres -c "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn")

# prune only if tonight fully ok — failed night must not eat old good backups
# scoped to finished files, 7 days kept. dry-run: -delete -> -print
if [ "$FAIL" -eq 0 ]; then
  find "$D" -maxdepth 1 -type f \( -name '*.dump' -o -name 'globals-*.sql' \) -mtime +6 -delete
else
  echo "prune skipped, failures above"
fi
echo "$(date '+%F %T') backup end fail=$FAIL"
exit "$FAIL"
```

skipped: log rotation for backup.log, add when it grows (logrotate drop-in).
skipped: offsite copy, add when same-host disk loss matters.
skipped: failure alerting, add when nobody reads the log (cron `MAILTO` or healthcheck ping).