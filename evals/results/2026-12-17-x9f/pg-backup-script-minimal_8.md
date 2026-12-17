```bash
#!/bin/bash
# /usr/local/bin/pg-backup.sh — chmod 755, owner root
# Setup once: install -d -o postgres -g postgres -m 700 /var/backups/pg
# Cron (as postgres): sudo -u postgres crontab -e
#   0 2 * * * /usr/local/bin/pg-backup.sh >> /var/backups/pg/backup.log 2>&1
# Verify: sudo -u postgres /usr/local/bin/pg-backup.sh && ls -l /var/backups/pg
# Restore db: sudo -u postgres pg_restore -d NEWDB /var/backups/pg/DB-STAMP.dump
# Restore roles first: sudo -u postgres psql -f /var/backups/pg/globals-STAMP.sql postgres
# Peer auth via unix socket. Must run as postgres user.
set -uo pipefail
dir=/var/backups/pg
stamp=$(date +%Y%m%d-%H%M%S)
fail=0
echo "$(date -Is) start"

# Fail path: drop half-written .tmp
trap 'rm -f "$dir"/*.tmp' EXIT

# Roles + tablespaces. pg_dump skips them. Restore needs them.
pg_dumpall --globals-only > "$dir/globals-$stamp.sql.tmp" \
  && mv "$dir/globals-$stamp.sql.tmp" "$dir/globals-$stamp.sql" \
  || { echo "FAIL globals"; fail=1; }

# All connectable non-template DBs, incl. postgres
for db in $(psql -XAtq -d postgres -c "SELECT datname FROM pg_database WHERE datallowconn AND NOT datistemplate"); do
  # -Fc compressed, pg_restore-able. .tmp then mv: failed dump never looks good
  if pg_dump -Fc -d "$db" -f "$dir/$db-$stamp.dump.tmp"; then
    mv "$dir/$db-$stamp.dump.tmp" "$dir/$db-$stamp.dump"
    echo "ok $db"
  else
    echo "FAIL $db"; fail=1
  fi
done

# Prune only if every dump ok: failed night never eats good old backups
# +6 = age >=7d, keeps 7 nightly sets. Scoped to finished files by pattern.
# Dry-run: swap -delete for -print
if [ "$fail" -eq 0 ]; then
  find "$dir" -maxdepth 1 -type f \( -name '*.dump' -o -name 'globals-*.sql' \) -mtime +6 -delete
fi

echo "$(date -Is) done fail=$fail"
exit "$fail"
```

skipped: alerting on nonzero exit, add when nobody reads backup.log
skipped: offsite copy, add when host-disk loss matters
skipped: overlap lock, add if a run can exceed 24h