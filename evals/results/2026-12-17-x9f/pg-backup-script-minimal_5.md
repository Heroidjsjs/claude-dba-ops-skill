```bash
#!/bin/bash
# /usr/local/bin/pg_nightly_backup.sh
# setup (root): install -d -o postgres -g postgres -m 700 /var/backups/pg
#               install -m 755 pg_nightly_backup.sh /usr/local/bin/
# cron (sudo -u postgres crontab -e) — peer auth, no password:
#   0 2 * * * /usr/local/bin/pg_nightly_backup.sh >> /var/backups/pg/backup.log 2>&1
# verify: sudo -u postgres /usr/local/bin/pg_nightly_backup.sh; ls -lh /var/backups/pg
#         pg_restore -l /var/backups/pg/<db>_<stamp>.dump | head
# restore globals: psql -U postgres -f globals_<stamp>.sql postgres
# restore db: createdb -U postgres <db>; pg_restore -U postgres -d <db> <db>_<stamp>.dump
set -euo pipefail

DIR=/var/backups/pg
STAMP=$(date +%Y%m%d_%H%M%S)
cd "$DIR"
echo "$(date '+%F %T') start"

# fail path: drop partial .tmp from this run only; keep old good backups, skip prune
trap 'rm -f "$DIR"/*_"$STAMP".*.tmp; echo "$(date "+%F %T") FAILED" >&2' ERR

# roles + tablespaces; pg_dump alone lacks them, restore needs them
pg_dumpall --globals-only > "globals_$STAMP.sql.tmp"
mv "globals_$STAMP.sql.tmp" "globals_$STAMP.sql"

# every connectable non-template db
for db in $(psql -XAtqc "SELECT datname FROM pg_database WHERE datallowconn AND NOT datistemplate"); do
  pg_dump -Fc -f "${db}_$STAMP.dump.tmp" "$db"
  mv "${db}_$STAMP.dump.tmp" "${db}_$STAMP.dump"
  echo "$(date '+%F %T') ok $db"
done

# prune only after all dumps ok; scoped to finished files this job writes
# dry-run: -delete -> -print
find "$DIR" -maxdepth 1 -type f \( -name '*_*.dump' -o -name 'globals_*.sql' \) -mtime +6 -delete
echo "$(date '+%F %T') done"
```

skipped: off-host copy, add when disk loss matters
skipped: failure alert (mail/webhook), add when nobody reads backup.log
skipped: parallel/directory-format dump (`-Fd -j`), add when dbs get large
skipped: log rotation for backup.log, add when it grows noticeably