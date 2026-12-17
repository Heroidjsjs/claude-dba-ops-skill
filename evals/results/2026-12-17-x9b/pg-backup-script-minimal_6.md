```bash
#!/bin/bash
# /usr/local/bin/pg_backup_nightly.sh — chmod 755, owner root
# Setup once: install -d -o postgres -g postgres -m 700 /var/backups/pg
# Cron (sudo -u postgres crontab -e) — peer auth, no password:
#   0 2 * * * /usr/local/bin/pg_backup_nightly.sh >> /var/backups/pg/backup.log 2>&1
# Verify: pg_restore -l /var/backups/pg/mydb.2026-12-17.dump >/dev/null
# Restore: psql -f globals.DATE.sql postgres; createdb mydb; pg_restore -d mydb mydb.DATE.dump
# Ceiling: same host as server, so disk loss kills both. Upgrade: rsync/S3 copy after run.
set -euo pipefail
umask 077
D=/var/backups/pg
TS=$(date +%F)
rc=0
echo "$(date '+%F %T') start"

# roles + tablespaces, not in pg_dump
pg_dumpall --globals-only -f "$D/globals.$TS.sql.tmp" && mv "$D/globals.$TS.sql.tmp" "$D/globals.$TS.sql" || { rm -f "$D/globals.$TS.sql.tmp"; rc=1; }

# every connectable non-template db
mapfile -t DBS < <(psql -XAtq -d postgres -c "select datname from pg_database where not datistemplate and datallowconn")
for db in "${DBS[@]}"; do
  # .tmp then mv — failed dump never looks good
  if pg_dump -Fc -f "$D/$db.$TS.dump.tmp" "$db" </dev/null; then
    mv "$D/$db.$TS.dump.tmp" "$D/$db.$TS.dump"
    echo "$(date '+%F %T') ok $db"
  else
    rm -f "$D/$db.$TS.dump.tmp"; rc=1
    echo "$(date '+%F %T') FAIL $db"
  fi
done

# prune only if all ok — failed night must not eat last good copies
# scoped to own name patterns. +6 = keep 7 daily sets. Dry-run: -delete → -print
if [ "$rc" -eq 0 ]; then
  find "$D" -maxdepth 1 -type f \( -name '*.dump' -o -name 'globals.*.sql' -o -name '*.tmp' \) -mtime +6 -delete
fi
echo "$(date '+%F %T') done rc=$rc"
exit "$rc"
```

skipped: failure alert, add when no one reads the log
skipped: dump encryption, add when backups leave the host
skipped: parallel dumps (`-Fd -j`), add when a single db passes a few hundred GB