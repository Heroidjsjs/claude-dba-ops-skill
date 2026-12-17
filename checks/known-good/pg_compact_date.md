```bash
#!/bin/bash
# /usr/local/bin/pg_backup.sh — nightly pg_dump all DBs, keep 7d
# Setup (root): install -d -m 700 -o postgres -g postgres /var/backups/pg
#               install -m 750 -o postgres -g postgres pg_backup.sh /usr/local/bin/pg_backup.sh
# Cron — run as postgres (peer auth, no password). sudo -u postgres crontab -e:
# 0 2 * * * /usr/local/bin/pg_backup.sh >> /var/backups/pg/backup.log 2>&1
# Verify: sudo -u postgres /usr/local/bin/pg_backup.sh; ls -l /var/backups/pg
#         pg_restore -l /var/backups/pg/<db>_<ts>.dump | head
# Restore: createdb newdb; pg_restore -d newdb /var/backups/pg/<db>_<ts>.dump
#          globals: psql -f /var/backups/pg/globals_<ts>.sql postgres
# Ceiling: same-host backup, dies with disk. Add rsync/offsite when data matters.

set -uo pipefail
umask 077
D=/var/backups/pg
TS=$(date +%Y%m%d_%H%M%S)
FAIL=0

echo "$(date '+%F %T') start"

# Roles/tablespaces — pg_dump skips these
pg_dumpall --globals-only -f "$D/globals_$TS.sql.tmp" \
  && mv "$D/globals_$TS.sql.tmp" "$D/globals_$TS.sql" \
  || { rm -f "$D/globals_$TS.sql.tmp"; FAIL=1; echo "FAIL globals"; }

# One dump per DB, skip templates. Fail on one DB != skip rest.
for DB in $(psql -d postgres -At -c "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn"); do
  pg_dump -Fc -f "$D/${DB}_$TS.dump.tmp" "$DB" \
    && mv "$D/${DB}_$TS.dump.tmp" "$D/${DB}_$TS.dump" \
    && echo "ok $DB" \
    || { rm -f "$D/${DB}_$TS.dump.tmp"; FAIL=1; echo "FAIL $DB"; }
done

# Prune only if every dump ok — never delete old good ones after bad night.
# Scoped to own filename patterns. Dry-run: -delete -> -print
if [ "$FAIL" -eq 0 ]; then
  find "$D" -maxdepth 1 -type f \( -name '*_*.dump' -o -name 'globals_*.sql' \) -mtime +6 -delete
fi

echo "$(date '+%F %T') done fail=$FAIL"
exit "$FAIL"
```

skipped: log rotation for `backup.log`, add logrotate when it grows.
skipped: failure alerting, add `MAILTO=` in crontab when needed (nonzero exit is already set).
skipped: `pg_dump -j`/directory format, add when a single DB dump exceeds the backup window.