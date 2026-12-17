```bash
#!/bin/bash
# /usr/local/bin/pg-backup.sh — chmod 750, owner postgres
# setup (root, once):
#   install -d -o postgres -g postgres -m 700 /var/backups/pg
#   touch /var/log/pg-backup.log && chown postgres /var/log/pg-backup.log
# cron (sudo -u postgres crontab -e), 02:15 nightly:
#   15 2 * * * /usr/local/bin/pg-backup.sh >> /var/log/pg-backup.log 2>&1
# peer auth as postgres OS user. no password needed.
# verify: sudo -u postgres /usr/local/bin/pg-backup.sh; ls -l /var/backups/pg
# restore one db: pg_restore -d newdb --create /var/backups/pg/<db>_<ts>.dump
#   (--create needs -d existing db, e.g. postgres)
# restore globals: psql -f /var/backups/pg/globals_<ts>.sql postgres
# prune dry-run: change -delete to -print

set -u -o pipefail
DIR=/var/backups/pg
TS=$(date +%Y%m%d_%H%M%S)
rc=0
echo "$(date '+%F %T') start"

# globals (roles, tablespaces) — dump per-db lacks them
if pg_dumpall --globals-only > "$DIR/globals_$TS.sql.tmp"; then
  mv "$DIR/globals_$TS.sql.tmp" "$DIR/globals_$TS.sql"
else
  rm -f "$DIR/globals_$TS.sql.tmp"; echo "FAIL globals"; rc=1
fi

# every connectable non-template db
for db in $(psql -X -At -d postgres -c "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn"); do
  if pg_dump -Fc -d "$db" -f "$DIR/${db}_$TS.dump.tmp"; then
    mv "$DIR/${db}_$TS.dump.tmp" "$DIR/${db}_$TS.dump"
    echo "ok $db"
  else
    rm -f "$DIR/${db}_$TS.dump.tmp"; echo "FAIL $db"; rc=1
  fi
done

# prune only if tonight all ok — failed night must not eat last good backups
# scope: finished files by name pattern only
if [ "$rc" -eq 0 ]; then
  find "$DIR" -maxdepth 1 -type f \( -name '*_*.dump' -o -name 'globals_*.sql' \) -mtime +6 -delete
fi

echo "$(date '+%F %T') done rc=$rc"
exit "$rc"
```

skipped: offsite copy, add when disk loss matters.
skipped: failure alert, add when nobody reads the log (cron `MAILTO` or healthcheck ping).
skipped: logrotate for `/var/log/pg-backup.log`, add when log grows.