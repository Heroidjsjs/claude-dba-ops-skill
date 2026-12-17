```bash
#!/bin/bash
# /usr/local/bin/pg_backup.sh — chmod 750, owner postgres
# Setup: install -d -o postgres -g postgres -m 750 /var/backups/pg
# Cron (crontab -u postgres -e; peer auth, no password):
#   0 2 * * * /usr/local/bin/pg_backup.sh >> /var/backups/pg/backup.log 2>&1
# Verify: sudo -u postgres /usr/local/bin/pg_backup.sh && ls -l /var/backups/pg
# Restore db: pg_restore -d <db> --create /var/backups/pg/<db>_<date>.dump  (connect to postgres db for --create)
# Restore globals: psql -f /var/backups/pg/globals_<date>.sql postgres
# Ceiling: dumps serial, same server disk. Upgrade: copy off-host (rsync/S3), pgBackRest for PITR.

set -euo pipefail
umask 077

DIR=/var/backups/pg
DATE=$(date +%F)
export PATH=/usr/lib/postgresql/16/bin:$PATH

echo "$(date -Is) backup start"

# globals = roles, tablespaces. pg_dump no cover.
pg_dumpall --globals-only > "$DIR/globals_$DATE.sql.tmp"
mv "$DIR/globals_$DATE.sql.tmp" "$DIR/globals_$DATE.sql"

# every non-template db that accepts connections
for db in $(psql -At -d postgres -c "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn"); do
  echo "$(date -Is) dump $db"
  # .tmp then mv: failed dump never looks good. set -e aborts on fail, purge below skipped.
  pg_dump -Fc -f "$DIR/${db}_$DATE.dump.tmp" "$db"
  mv "$DIR/${db}_$DATE.dump.tmp" "$DIR/${db}_$DATE.dump"
done

# purge only after all dumps ok. scope: own name patterns only.
# dry-run: swap -delete for -print
find "$DIR" -maxdepth 1 -type f \( -name '*.dump' -o -name 'globals_*.sql' -o -name '*.tmp' \) -mtime +7 -delete

echo "$(date -Is) backup done"
```

skipped: off-host copy, add when disk shares failure domain with server
skipped: backup.log rotation, add logrotate when log grows
skipped: failure alerting, add `MAILTO=` in crontab or a monitoring hook when unattended