```bash
#!/bin/bash
# /usr/local/bin/pg-backup.sh — owner postgres, chmod 750
# setup: install -d -o postgres -g postgres -m 700 /var/backups/pg
# cron, postgres user (peer auth, no password): sudo crontab -u postgres -e
#   0 2 * * * /usr/local/bin/pg-backup.sh >> /var/backups/pg/backup.log 2>&1
# verify: sudo -u postgres /usr/local/bin/pg-backup.sh; ls -l /var/backups/pg
# restore db: sudo -u postgres pg_restore -C -d postgres /var/backups/pg/mydb_2026-12-17.dump
# restore globals (roles, tablespaces) first: sudo -u postgres psql -f /var/backups/pg/globals_2026-12-17.sql postgres
# ceiling: pg_dump = logical, one snapshot per db, not cross-db consistent. Need PITR → pg_basebackup + WAL archiving.
set -uo pipefail
d=/var/backups/pg
ts=$(date +%F)
rc=0
echo "$(date -Is) start"

# globals: roles, tablespaces. pg_dump skips these. Restore needs them.
if pg_dumpall --globals-only > "$d/globals_$ts.sql.tmp"; then
  mv "$d/globals_$ts.sql.tmp" "$d/globals_$ts.sql"
else
  rm -f "$d/globals_$ts.sql.tmp"; rc=1; echo "FAIL globals"
fi

# every non-template db that accepts connections
while read -r db; do
  # .tmp then mv: failed dump never looks like good backup
  if pg_dump -Fc -f "$d/${db}_$ts.dump.tmp" "$db"; then
    mv "$d/${db}_$ts.dump.tmp" "$d/${db}_$ts.dump"
    echo "ok $db"
  else
    rm -f "$d/${db}_$ts.dump.tmp"; rc=1; echo "FAIL $db"
  fi
done < <(psql -XAtq -d postgres -c "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn")

# prune only on full success: failed night must not shrink good set
# scope: finished files this job writes. dry-run: -delete → -print
if [ "$rc" -eq 0 ]; then
  find "$d" -maxdepth 1 -type f \( -name '*.dump' -o -name 'globals_*.sql' \) -mtime +6 -delete
fi

echo "$(date -Is) done rc=$rc"
exit "$rc"
```

skipped: log rotation for `backup.log`, add when it grows (logrotate stanza).
skipped: failure alert (mail/webhook), add when nobody reads the log. Cron mails nonzero output only if MAILTO is set.
skipped: offsite copy, add when same-host backups aren't acceptable.