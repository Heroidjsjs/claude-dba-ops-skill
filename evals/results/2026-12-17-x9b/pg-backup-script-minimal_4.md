```bash
#!/bin/bash
# /usr/local/bin/pg_backup.sh — nightly pg_dump all DBs, keep 7d
# Setup (root): install -m755 pg_backup.sh /usr/local/bin/ ; install -d -o postgres -g postgres -m700 /var/backups/pg
# Cron (crontab -u postgres -e) — postgres user = peer auth, no password:
#   0 2 * * * /usr/local/bin/pg_backup.sh >> /var/backups/pg/backup.log 2>&1
# Verify: pg_restore -l /var/backups/pg/<db>-<date>.dump | head
# Restore: createdb new && pg_restore -d new <file> ; globals: psql -f globals-<date>.sql postgres
# Dry-run prune: change -delete to -print below.
# Ceiling: single node, sequential, no lock. Bigger → pgBackRest / WAL archiving.
set -uo pipefail
umask 077
D=/var/backups/pg
TS=$(date +%F)
fail=0
echo "$(date '+%F %T') start"

# roles + tablespaces — pg_dump no cover, restore need
if pg_dumpall --globals-only > "$D/globals-$TS.sql.tmp"; then
  mv "$D/globals-$TS.sql.tmp" "$D/globals-$TS.sql"
else
  echo "FAIL globals"; rm -f "$D/globals-$TS.sql.tmp"; fail=1
fi

# datallowconn skip template0 (not connectable)
while read -r db; do
  f="$D/$db-$TS.dump"
  if pg_dump -Fc -f "$f.tmp" "$db"; then
    mv "$f.tmp" "$f"; echo "ok $db"
  else
    echo "FAIL $db"; rm -f "$f.tmp"; fail=1
  fi
done < <(psql -XAtq -d postgres -c "SELECT datname FROM pg_database WHERE datallowconn")

# prune only if all ok — failing job must not eat last good backups
# scoped to own filenames only
if [ "$fail" -eq 0 ]; then
  find "$D" -maxdepth 1 -type f \( -name '*-????-??-??.dump' -o -name 'globals-????-??-??.sql' \) -mtime +7 -delete
fi
echo "$(date '+%F %T') done fail=$fail"
exit "$fail"
```

skipped: off-host copy, add when disk loss matters.
skipped: failure alert (mail/healthcheck), add when nobody reads backup.log.
skipped: `backup.log` rotation, add when it grows. Logrotate entry for `/var/backups/pg/backup.log`.