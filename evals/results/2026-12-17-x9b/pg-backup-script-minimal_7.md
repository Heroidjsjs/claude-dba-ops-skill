```bash
#!/bin/bash
# /usr/local/bin/pg_backup.sh — chmod 750, owner postgres
# Setup: install -d -o postgres -g postgres -m 700 /var/backups/pg
# Cron (sudo crontab -u postgres -e) — peer auth, no password:
# 0 2 * * * /usr/local/bin/pg_backup.sh >> /var/backups/pg/backup.log 2>&1
# Verify: sudo -u postgres /usr/local/bin/pg_backup.sh && ls -l /var/backups/pg
# Restore db: pg_restore -C -d postgres /var/backups/pg/DB_STAMP.dump
# Restore globals (roles, tablespaces): psql -f /var/backups/pg/globals_STAMP.sql postgres
# Retention dry-run: change -delete to -print
# Limit: single node, full dump each night, no offsite copy.
set -euo pipefail

D=/var/backups/pg
S=$(date +%Y%m%d_%H%M%S)

# Fail anywhere -> drop partial .tmp from this run. Old backups untouched.
trap 'rm -f "$D"/*_"$S".*tmp; echo "$(date -Is) FAILED"' ERR

echo "$(date -Is) start"

# Globals: roles + tablespaces. pg_dump does not hold them; restore needs them.
pg_dumpall --globals-only > "$D/globals_$S.sql.tmp"
mv "$D/globals_$S.sql.tmp" "$D/globals_$S.sql"

# Every non-template db that accepts connections.
psql -XAtq -d postgres -c "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn" |
while read -r db; do
  pg_dump -Fc -f "$D/${db}_$S.dump.tmp" "$db"
  mv "$D/${db}_$S.dump.tmp" "$D/${db}_$S.dump"
  echo "$(date -Is) ok $db"
done

# Prune only after all dumps ok. Scope: own name patterns, this dir only.
# +6 = age >=7 days -> keeps 7 nightly sets.
find "$D" -maxdepth 1 -type f \( -name '*_*.dump' -o -name 'globals_*.sql' -o -name '*.tmp' \) -mtime +6 -delete

echo "$(date -Is) done"
```

skipped: offsite copy, add when disk loss on this host matters
skipped: continue-past-one-failed-db, add when one bad db shouldn't block the rest
skipped: `pg_dump -j` parallel, add when dumps outlast the window (needs `-Fd`)