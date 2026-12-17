```bash
#!/bin/bash
# /usr/local/bin/pg_backup.sh — nightly dump, all DBs, local PG16, keep 7 days
# Setup:  sudo install -d -o postgres -g postgres -m 700 /var/backups/pg
#         sudo install -m 755 pg_backup.sh /usr/local/bin/pg_backup.sh
# Cron:   echo '30 1 * * * postgres /usr/local/bin/pg_backup.sh >> /var/backups/pg/backup.log 2>&1' | sudo tee /etc/cron.d/pg-backup
# Runs as postgres → peer auth over local socket, no password file
set -euo pipefail
umask 077

echo "$(date -Is) start"
dir=/var/backups/pg/$(date +%F)
mkdir -p "$dir"

# Per PG16 docs: pg_dump skips roles/tablespaces → pg_dumpall --globals-only
pg_dumpall --globals-only > "$dir/globals.sql"

# Assignment, not pipe → psql failure trips set -e
dbs=$(psql -AtX -d postgres -c "SELECT datname FROM pg_database WHERE datallowconn AND NOT datistemplate")
while IFS= read -r db; do
  pg_dump -Fc -d "$db" -f "$dir/$db.dump"   # -Fc: compressed, pg_restore-able, selective restore
done <<< "$dbs"

# Prune reached only if every dump succeeded (set -e) → failed night never eats old backups
# -mtime +6 + runs after dumps → keeps today + 6 prior. Dry-run: swap -exec rm -rf {} + → -print
find /var/backups/pg -mindepth 1 -maxdepth 1 -type d -name '20??-??-??' -mtime +6 -exec rm -rf {} +
echo "$(date -Is) done"

# Verify: sudo -u postgres pg_restore -l /var/backups/pg/$(date +%F)/mydb.dump | head
# Restore: sudo -u postgres psql -d postgres -f /var/backups/pg/2026-12-09/globals.sql
#          sudo -u postgres pg_restore -C -d postgres /var/backups/pg/2026-12-09/mydb.dump   # -C recreates DB
```
skipped: off-host copy, add when box loss must be survivable (same-disk dumps die with server).
skipped: failure alerting beyond log, add when nobody reads backup.log — `MAILTO=` in /etc/cron.d/pg-backup or monitor log for "done".
skipped: PITR (WAL archiving / pgBackRest), add when RPO < 24h.
