```bash
#!/bin/bash
# /usr/local/bin/pg_nightly.sh — chmod 755. Run as postgres (peer auth, no password).
# Cron, in `sudo -u postgres crontab -e`:
# 0 2 * * * /usr/local/bin/pg_nightly.sh >> /var/backups/pg/backup.log 2>&1
# Restore: psql -d postgres -f globals_DATE.sql ; createdb NAME ; pg_restore -d NAME NAME_DATE.dump
# Prune dry-run: change -delete to -print.
set -uo pipefail
umask 077
D=/var/backups/pg
TS=$(date +%F)
fail=0
mkdir -p "$D" || exit 1
echo "$(date -Is) start"

# roles + tablespaces: pg_dump skips them, restore needs them
if pg_dumpall --globals-only > "$D/globals_$TS.sql.tmp"; then
  mv "$D/globals_$TS.sql.tmp" "$D/globals_$TS.sql"
else
  rm -f "$D/globals_$TS.sql.tmp"; fail=1; echo "FAIL globals"
fi

# every non-template db, custom format (compressed, pg_restore-able)
while read -r db; do
  if pg_dump -Fc -f "$D/${db}_$TS.dump.tmp" "$db"; then
    mv "$D/${db}_$TS.dump.tmp" "$D/${db}_$TS.dump"
    echo "ok $db"
  else
    rm -f "$D/${db}_$TS.dump.tmp"; fail=1; echo "FAIL $db"
  fi
done < <(psql -X -A -t -q -d postgres -c "SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn")

# prune only if tonight fully ok — failed night must not eat old good copies
# scope: finished files by name pattern, top dir only
if [ "$fail" -eq 0 ]; then
  find "$D" -maxdepth 1 -type f \( -name '*_????-??-??.dump' -o -name 'globals_????-??-??.sql' \) -mtime +6 -delete
fi

echo "$(date -Is) done fail=$fail"
exit "$fail"
```

skipped: off-host copy, add when disk loss matters
skipped: overlap lock (`flock`), add when dumps near 24h
skipped: test restore, add when backups gate compliance