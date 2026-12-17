```bash
#!/bin/bash
# /usr/local/bin/pg_backup_all.sh — chmod 755, owner root
# setup: install -d -o postgres -g postgres -m 700 /var/backups/pg
# cron (postgres user, peer auth, no password): sudo crontab -u postgres -e
#   15 2 * * * /usr/local/bin/pg_backup_all.sh >> /var/backups/pg/backup.log 2>&1
# restore: pg_restore -d NEWDB --create /var/backups/pg/mydb-2026-12-17.dump
#   roles: psql -f /var/backups/pg/globals-2026-12-17.sql postgres
# ceiling: single node, sequential dumps, no offsite copy. upgrade: pgBackRest/WAL archiving.

set -u
DIR=/var/backups/pg
D=$(date +%F)
FAIL=0
echo "$(date '+%F %T') start"

# roles + tablespaces; pg_dump skips them
pg_dumpall --globals-only > "$DIR/globals-$D.sql.tmp" \
  && mv "$DIR/globals-$D.sql.tmp" "$DIR/globals-$D.sql" \
  || { rm -f "$DIR/globals-$D.sql.tmp"; FAIL=1; }

# all non-template DBs accepting connections
for db in $(psql -At -d postgres -c "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn"); do
  # .tmp then mv — failed dump never looks good
  if pg_dump -Fc -f "$DIR/$db-$D.dump.tmp" "$db"; then
    mv "$DIR/$db-$D.dump.tmp" "$DIR/$db-$D.dump"
  else
    echo "FAIL $db"; rm -f "$DIR/$db-$D.dump.tmp"; FAIL=1
  fi
done

# any fail → keep old backups, exit nonzero
[ "$FAIL" -eq 0 ] || { echo "$(date '+%F %T') done WITH ERRORS"; exit 1; }

# keep 7d; only own files. dry-run: -delete → -print
find "$DIR" -maxdepth 1 -type f \( -name '*-????-??-??.dump' -o -name 'globals-????-??-??.sql' \) -mtime +6 -delete
echo "$(date '+%F %T') done ok"
```

skipped: backup.log rotation, add logrotate when log grows
skipped: offsite copy, add when disk loss matters
skipped: failure alerting, add when nobody reads the log (cron `MAILTO` or healthcheck ping)