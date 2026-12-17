```bash
#!/bin/bash
# /usr/local/bin/pg_backup_nightly.sh — chmod 755
# setup: install -d -o postgres -g postgres -m 700 /var/backups/pg
#        touch /var/log/pg_backup.log && chown postgres /var/log/pg_backup.log
# cron (crontab -u postgres -e) — run as postgres, peer auth, no password:
# 0 2 * * * /usr/local/bin/pg_backup_nightly.sh >> /var/log/pg_backup.log 2>&1
# verify: ls -lh /var/backups/pg; pg_restore -l /var/backups/pg/<db>_<ts>.dump >/dev/null
# restore: createdb newdb && pg_restore -d newdb /var/backups/pg/<db>_<ts>.dump
#          roles: psql -f /var/backups/pg/globals_<ts>.sql postgres
set -uo pipefail
D=/var/backups/pg
TS=$(date +%F_%H%M)
RC=0
echo "[$(date '+%F %T')] backup start"

# roles/tablespaces — pg_dump skip these, restore need them
pg_dumpall --globals-only -f "$D/globals_$TS.sql.tmp" \
  && mv "$D/globals_$TS.sql.tmp" "$D/globals_$TS.sql" \
  || { rm -f "$D/globals_$TS.sql.tmp"; RC=1; echo "FAIL globals"; }

# every non-template db, custom format (compressed, pg_restore-able)
for db in $(psql -XAtq -d postgres -c "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn"); do
  if pg_dump -Fc -f "$D/${db}_$TS.dump.tmp" "$db"; then
    mv "$D/${db}_$TS.dump.tmp" "$D/${db}_$TS.dump"
    echo "ok $db"
  else
    rm -f "$D/${db}_$TS.dump.tmp"; RC=1; echo "FAIL $db"
  fi
done

# prune only on full success — failed night must not eat last good backups
# scope: this job's own names only. dry-run: -delete -> -print
# ceiling: no offsite copy, same disk — add rsync/S3 push when need DR
if [ $RC -eq 0 ]; then
  find "$D" -maxdepth 1 -type f \( -name '*_*.dump' -o -name 'globals_*.sql' \) -mtime +6 -delete
fi
echo "[$(date '+%F %T')] backup done rc=$RC"
exit $RC
```

skipped: offsite copy, add when disk loss unacceptable
skipped: alerting on non-zero exit, add when no one reads the log
skipped: parallel dumps (`-Fd -j`), add when dump window too long