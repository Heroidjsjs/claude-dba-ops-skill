```bash
#!/bin/bash
# /usr/local/bin/pg-backup.sh — nightly pg_dump all DBs, keep 7d. PG16.
# Setup (root): install -d -o postgres -g postgres -m 700 /var/backups/pg
#               chmod 755 /usr/local/bin/pg-backup.sh
# Cron (/etc/cron.d/pg-backup), runs as postgres, peer auth, no password:
#   15 2 * * * postgres /usr/local/bin/pg-backup.sh >> /var/backups/pg/pg-backup.log 2>&1
# Test: sudo -u postgres /usr/local/bin/pg-backup.sh && ls -l /var/backups/pg
# Restore DB: pg_restore -d <db> --clean --if-exists /var/backups/pg/<db>_<date>.dump
# Restore roles/tablespaces first: psql -f /var/backups/pg/globals_<date>.sql postgres
set -uo pipefail
D=/var/backups/pg
TS=$(date +%F)
FAIL=0
echo "$(date '+%F %T') start"

# globals = roles, tablespaces; pg_dump skips them, restore needs them
if pg_dumpall --globals-only > "$D/globals_$TS.sql.tmp"; then
  mv "$D/globals_$TS.sql.tmp" "$D/globals_$TS.sql"
else
  rm -f "$D/globals_$TS.sql.tmp"; FAIL=1; echo "FAIL globals"
fi

# skip templates, skip datallowconn=false
for db in $(psql -qAtX -d postgres -c "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn"); do
  if pg_dump -Fc -f "$D/${db}_$TS.dump.tmp" "$db"; then
    mv "$D/${db}_$TS.dump.tmp" "$D/${db}_$TS.dump"
    echo "$(date '+%F %T') ok $db"
  else
    rm -f "$D/${db}_$TS.dump.tmp"; FAIL=1; echo "$(date '+%F %T') FAIL $db"
  fi
done

# any failure = no prune, old good backups stay
if [ "$FAIL" -ne 0 ]; then echo "$(date '+%F %T') done WITH ERRORS, prune skipped"; exit 1; fi

# only finished files this job writes; +6 = age >=7d. Dry-run: -delete -> -print
find "$D" -maxdepth 1 -type f \( -name '*_????-??-??.dump' -o -name 'globals_????-??-??.sql' \) -mtime +6 -delete
echo "$(date '+%F %T') done"
```

skipped: log rotation for `pg-backup.log`, add when it grows
skipped: failure alerting (mail/webhook), add when nobody reads the log
skipped: offsite copy, add when same-host backups aren't enough