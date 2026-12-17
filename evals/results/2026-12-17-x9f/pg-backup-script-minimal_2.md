```bash
#!/bin/bash
# /usr/local/bin/pg-backup.sh — chmod 755, owner root
# Setup: install -d -o postgres -g postgres -m 700 /var/backups/pg
# Cron, /etc/cron.d/pg-backup (runs as postgres, peer auth over socket, no password):
#   0 2 * * * postgres /usr/local/bin/pg-backup.sh >> /var/log/pg-backup.log 2>&1
# Verify: sudo -u postgres /usr/local/bin/pg-backup.sh && ls -l /var/backups/pg
# Restore db:      sudo -u postgres pg_restore -d <db> --clean --if-exists /var/backups/pg/<db>_<ts>.dump
#   (db missing: createdb <db> first, or pg_restore -C -d postgres)
# Restore globals: sudo -u postgres psql -f /var/backups/pg/globals_<ts>.sql postgres
# Ceiling: single node, local disk only. No offsite copy; add rsync/S3 push when host loss matters.
# Ceiling: dump per DB = separate snapshots, not cross-DB consistent. Fine unless DBs reference each other.

set -uo pipefail
DIR=/var/backups/pg
TS=$(date +%Y%m%d_%H%M%S)
FAIL=0
echo "$(date -Is) start"

# globals = roles + tablespaces. pg_dump skips them. Restore needs them.
if pg_dumpall --globals-only > "$DIR/globals_$TS.sql.tmp"; then
  mv "$DIR/globals_$TS.sql.tmp" "$DIR/globals_$TS.sql"
else
  rm -f "$DIR/globals_$TS.sql.tmp"; FAIL=1; echo "FAIL globals"
fi

# non-template DBs only. template0 not connectable. -Fc = compressed, pg_restore-able.
for db in $(psql -XAt -d postgres -c "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn"); do
  if pg_dump -Fc -f "$DIR/${db}_$TS.dump.tmp" "$db"; then
    mv "$DIR/${db}_$TS.dump.tmp" "$DIR/${db}_$TS.dump"
    echo "$(date -Is) ok $db"
  else
    rm -f "$DIR/${db}_$TS.dump.tmp"; FAIL=1; echo "FAIL $db"
  fi
done

# prune only if all ok. Failed night must not eat last good backups.
# Scope: finished files by name pattern in $DIR. 7 days kept. Dry-run: -delete -> -print
if [ "$FAIL" -eq 0 ]; then
  find "$DIR" -maxdepth 1 -type f \( -name '*_[0-9]*_[0-9]*.dump' -o -name 'globals_*.sql' \) -mtime +6 -delete
else
  echo "$(date -Is) prune skipped, failures"
fi

echo "$(date -Is) done fail=$FAIL"
exit "$FAIL"
```

skipped: alerting on non-zero exit, add when no one reads the log
skipped: backup verification (`pg_restore -l`), add when restore tests matter
skipped: lock against overlapping runs, add when dumps near 24h