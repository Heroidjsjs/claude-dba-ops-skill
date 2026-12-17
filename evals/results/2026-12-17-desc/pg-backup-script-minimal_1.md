```bash
#!/bin/bash
# /usr/local/bin/pg_backup.sh — chmod 755, owner root
# setup: install -d -o postgres -g postgres -m 700 /var/backups/pg
# cron (sudo -u postgres crontab -e), 02:00 nightly, peer auth, no password:
#   0 2 * * * /usr/local/bin/pg_backup.sh >> /var/backups/pg/backup.log 2>&1
# verify: sudo -u postgres /usr/local/bin/pg_backup.sh && ls -l /var/backups/pg
#         pg_restore -l /var/backups/pg/<db>-<date>.dump | head
# restore: createdb newdb && pg_restore -d newdb <db>-<date>.dump
#          roles first: psql -f globals-<date>.sql postgres
set -euo pipefail
umask 077
D=/var/backups/pg
TS=$(date +%F)
echo "$(date '+%F %T') start"
# fail = drop half-written .tmp, never prune
trap 'rm -f "$D"/*.tmp; echo "$(date "+%F %T") FAILED" >&2' ERR

# all connectable non-template dbs
mapfile -t DBS < <(psql -XAtq -d postgres -c "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn")

for db in "${DBS[@]}"; do
  pg_dump -Fc -f "$D/$db-$TS.dump.tmp" "$db"
  mv "$D/$db-$TS.dump.tmp" "$D/$db-$TS.dump"
done

# roles + tablespaces: not in pg_dump, restore needs them
pg_dumpall --globals-only -f "$D/globals-$TS.sql.tmp"
mv "$D/globals-$TS.sql.tmp" "$D/globals-$TS.sql"

# prune only after all dumps ok; only finished backup files; +6 = keep 7 days
# dry-run: -delete -> -print
find "$D" -maxdepth 1 -type f \( -name '*.dump' -o -name 'globals-*.sql' \) -mtime +6 -delete
echo "$(date '+%F %T') done: ${#DBS[@]} dbs"
```

skipped: off-host copy, add when disk loss matters
skipped: failure alerting (cron `MAILTO` or monitor on `backup.log`), add when unattended
skipped: log rotation for `backup.log`, add when it grows