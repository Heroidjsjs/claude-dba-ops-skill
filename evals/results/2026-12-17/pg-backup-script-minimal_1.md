```bash
#!/bin/bash
# /usr/local/bin/pg-nightly-backup.sh — run as postgres (peer auth, no password)
# setup: install -d -o postgres -g postgres -m 700 /var/backups/pg
#        chmod 755 /usr/local/bin/pg-nightly-backup.sh
# cron (crontab -u postgres -e):
# 0 2 * * * /usr/local/bin/pg-nightly-backup.sh >> /var/backups/pg/backup.log 2>&1
set -uo pipefail
D=/var/backups/pg
TS=$(date +%F)
FAIL=0
echo "$(date -Is) start"

# non-template, connectable dbs
for DB in $(psql -d postgres -Atc "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn"); do
  # .tmp then mv — failed dump never looks good
  if pg_dump -Fc -f "$D/$DB-$TS.dump.tmp" "$DB"; then
    mv "$D/$DB-$TS.dump.tmp" "$D/$DB-$TS.dump"
  else
    rm -f "$D/$DB-$TS.dump.tmp"; FAIL=1; echo "$(date -Is) FAIL $DB"
  fi
done

# roles + tablespaces — pg_dump skips them, needed for restore
if pg_dumpall --globals-only -f "$D/globals-$TS.sql.tmp"; then
  mv "$D/globals-$TS.sql.tmp" "$D/globals-$TS.sql"
else
  rm -f "$D/globals-$TS.sql.tmp"; FAIL=1; echo "$(date -Is) FAIL globals"
fi

# prune only if all dumps ok — never delete old good backups after bad night
# dry-run: -delete -> -print
[ "$FAIL" -eq 0 ] && find "$D" -maxdepth 1 -type f \( -name '*.dump' -o -name '*.sql' \) -mtime +6 -delete

echo "$(date -Is) done fail=$FAIL"
exit "$FAIL"
```

Restore: `pg_restore -d mydb --clean --if-exists /var/backups/pg/mydb-2026-12-17.dump`. Globals: `psql -d postgres -f globals-2026-12-17.sql`.

- skipped: log rotation for `backup.log`. Add a logrotate stanza when it grows.
- skipped: off-host copy. Add when this disk is the only copy, because the dumps die with the box.
- skipped: failure alerting. Add `MAILTO=` in the crontab, since the script exits non-zero on failure.