```bash
#!/bin/bash
# /usr/local/bin/pg_backup_all.sh — run as postgres, chmod 750
# setup: install -d -o postgres -g postgres -m 700 /var/backups/pg
# cron (crontab -u postgres -e): 15 2 * * * /usr/local/bin/pg_backup_all.sh >> /var/backups/pg/backup.log 2>&1
# verify: ls -lh /var/backups/pg; pg_restore --list /var/backups/pg/<db>_<ts>.dump | head
# restore: roles first: psql -f globals_<ts>.sql postgres; then: pg_restore -C -d postgres <db>_<ts>.dump
set -euo pipefail

DIR=/var/backups/pg
TS=$(date +%Y%m%d_%H%M%S)
cd "$DIR"

# fail path: rm half-written .tmp, keep old backups, no prune
trap 'rc=$?; [ $rc -ne 0 ] && { rm -f "$DIR"/*.tmp; echo "$(date -Is) FAIL rc=$rc"; }' EXIT

echo "$(date -Is) start"

# roles + tablespaces — pg_dump skips them, restore needs them
pg_dumpall --globals-only > "globals_$TS.sql.tmp"
mv "globals_$TS.sql.tmp" "globals_$TS.sql"

# every db that accepts connections, skip templates
for db in $(psql -XAtd postgres -c "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn"); do
  pg_dump -Fc -f "${db}_$TS.dump.tmp" "$db"
  mv "${db}_$TS.dump.tmp" "${db}_$TS.dump"
done

# prune only after all dumps ok; only our finished files; +6 = age >=7d, leaves 7 nightly sets
find "$DIR" -maxdepth 1 -type f \( -name '*_*.dump' -o -name 'globals_*.sql' \) -mtime +6 -print -delete

echo "$(date -Is) ok"
```

Dry-run prune: change `-print -delete` to `-print`.

skipped: offsite copy, add when same-disk loss unacceptable
skipped: `backup.log` rotation, add logrotate when it grows
skipped: failure alert, add `MAILTO` or healthcheck ping when unattended