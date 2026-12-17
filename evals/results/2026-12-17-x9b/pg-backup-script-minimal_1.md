```bash
#!/bin/bash
# /usr/local/bin/pg-backup.sh — run as postgres (peer auth, no password)
# Setup: install -d -o postgres -g postgres -m 700 /var/backups/pg
#        chmod 755 /usr/local/bin/pg-backup.sh
# Cron: /etc/cron.d/pg-backup
#   0 2 * * * postgres /usr/local/bin/pg-backup.sh >> /var/log/pg-backup.log 2>&1
# Restore one db: pg_restore -d NAME --create /var/backups/pg/NAME_YYYY-MM-DD.dump
#   (--create needs -d to a existing db, e.g. postgres)
# Restore roles first: psql -f /var/backups/pg/globals_YYYY-MM-DD.sql postgres
# Dry-run prune: swap -delete for -print
# Ceiling: dumps serial, same host, no offsite copy. Upgrade: pgBackRest/WAL archiving for PITR.
set -uo pipefail

DIR=/var/backups/pg
DAY=$(date +%F)
FAIL=0

echo "$(date -Is) start"

# Globals (roles, tablespaces) — pg_dump skips them, restore needs them
pg_dumpall --globals-only > "$DIR/globals_$DAY.sql.tmp" \
  && mv "$DIR/globals_$DAY.sql.tmp" "$DIR/globals_$DAY.sql" \
  || { rm -f "$DIR/globals_$DAY.sql.tmp"; FAIL=1; echo "FAIL globals"; }

# Every connectable non-template db
for DB in $(psql -d postgres -At -c "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn"); do
  # .tmp then mv — failed dump never looks like good backup
  if pg_dump -Fc -f "$DIR/${DB}_$DAY.dump.tmp" "$DB"; then
    mv "$DIR/${DB}_$DAY.dump.tmp" "$DIR/${DB}_$DAY.dump"
    echo "ok $DB"
  else
    rm -f "$DIR/${DB}_$DAY.dump.tmp"
    FAIL=1
    echo "FAIL $DB"
  fi
done

# Any failure → skip prune, keep old good backups
if [ "$FAIL" -ne 0 ]; then
  echo "$(date -Is) done WITH FAILURES, no prune"
  exit 1
fi

# Prune only own files: dir + name pattern. +6 = keep 7 days (age 0-6)
find "$DIR" -maxdepth 1 -type f \( -name '*_????-??-??.dump' -o -name 'globals_????-??-??.sql' \) -mtime +6 -delete
echo "$(date -Is) done ok"
```

Cron file `/etc/cron.d/pg-backup`:
```
0 2 * * * postgres /usr/local/bin/pg-backup.sh >> /var/log/pg-backup.log 2>&1
```
`/var/log/pg-backup.log` needs: `install -o postgres -g postgres -m 640 /dev/null /var/log/pg-backup.log`

skipped: logrotate for pg-backup.log, add when log grows noticeable
skipped: offsite copy, add when host loss matters
skipped: failure alerting, add when nobody reads the log