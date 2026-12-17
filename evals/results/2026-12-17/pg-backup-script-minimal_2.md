```bash
#!/bin/bash
# /usr/local/bin/pg_backup.sh  (chmod 755, owner root)
# setup once: install -d -o postgres -g postgres -m 700 /var/backups/pg
# run as postgres — peer auth on local socket, no password
set -euo pipefail
d=/var/backups/pg
ts=$(date +%F)
fail=0
echo "$(date -Is) start"

# assign first — set -e ignores failure inside for-list $()
dbs=$(psql -XAtq -d postgres -c "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn")

for db in $dbs; do
  # .tmp then mv — failed dump never looks good
  if pg_dump -Fc -f "$d/$db-$ts.dump.tmp" "$db"; then
    mv "$d/$db-$ts.dump.tmp" "$d/$db-$ts.dump"
  else
    rm -f "$d/$db-$ts.dump.tmp"; fail=1; echo "FAIL $db" >&2
  fi
done

# roles + tablespaces — pg_dump skips these
if pg_dumpall --globals-only | gzip > "$d/globals-$ts.sql.gz.tmp"; then
  mv "$d/globals-$ts.sql.gz.tmp" "$d/globals-$ts.sql.gz"
else
  rm -f "$d/globals-$ts.sql.gz.tmp"; fail=1; echo "FAIL globals" >&2
fi

# prune only if all ok — never delete old good backups after bad night
# dry-run: -delete → -print
[ "$fail" -eq 0 ] && find "$d" -type f ! -name backup.log -mtime +6 -delete

echo "$(date -Is) done fail=$fail"
exit "$fail"

# cron: /etc/cron.d/pg_backup
# 15 2 * * * postgres /usr/local/bin/pg_backup.sh >> /var/backups/pg/backup.log 2>&1
# test: sudo -u postgres /usr/local/bin/pg_backup.sh
# restore: sudo -u postgres createdb mydb && sudo -u postgres pg_restore -d mydb /var/backups/pg/mydb-2026-12-17.dump
```

skipped: backup.log rotation, add when it gets big (logrotate).
skipped: off-host copy, add when disk loss matters (rsync/rclone after prune).
skipped: parallel dumps (`-Fd -j`), add when dump window too long.