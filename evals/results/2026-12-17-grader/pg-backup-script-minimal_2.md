```bash
#!/bin/bash
# /usr/local/bin/pg_backup_nightly.sh
# setup (root): install -d -o postgres -g postgres -m 700 /var/backups/pg
#               install -m 755 pg_backup_nightly.sh /usr/local/bin/
# cron (postgres user, `sudo -u postgres crontab -e`), peer auth, no password:
# 15 2 * * * /usr/local/bin/pg_backup_nightly.sh >> /var/backups/pg/backup.log 2>&1
# verify: sudo -u postgres /usr/local/bin/pg_backup_nightly.sh; pg_restore -l /var/backups/pg/<db>.<ts>.dump
# restore: createdb newdb; pg_restore -d newdb /var/backups/pg/<db>.<ts>.dump
# prune dry-run: swap -delete for -print

set -uo pipefail
umask 077
D=/var/backups/pg
TS=$(date +%F_%H%M)
fail=0

echo "$(date -Is) start"

# all connectable non-template dbs
while IFS= read -r db; do
  # write .tmp then mv — failed dump never looks good
  if pg_dump -Fc -f "$D/$db.$TS.dump.tmp" "$db"; then
    mv "$D/$db.$TS.dump.tmp" "$D/$db.$TS.dump"
  else
    echo "$(date -Is) FAIL $db"; rm -f "$D/$db.$TS.dump.tmp"; fail=1
  fi
done < <(psql -XAtq -d postgres -c "SELECT datname FROM pg_database WHERE datallowconn AND NOT datistemplate")

# roles + tablespaces — pg_dump skips them, needed for full restore
if pg_dumpall --globals-only -f "$D/globals.$TS.sql.tmp"; then
  mv "$D/globals.$TS.sql.tmp" "$D/globals.$TS.sql"
else
  echo "$(date -Is) FAIL globals"; rm -f "$D/globals.$TS.sql.tmp"; fail=1
fi

# prune only if all ok — failed night must not eat old good backups
# -mtime +6 = age >=7d. scope: this dir, *.dump / *.sql only
if [ "$fail" = 0 ]; then
  find "$D" -maxdepth 1 -type f \( -name '*.dump' -o -name '*.sql' \) -mtime +6 -delete
fi

echo "$(date -Is) done fail=$fail"
exit "$fail"
```

skipped: log rotation for `backup.log`, add logrotate when it grows
skipped: offsite copy, add rsync/S3 push when same-disk loss matters
skipped: failure alerting, add `MAILTO=` in crontab or a monitoring ping when needed