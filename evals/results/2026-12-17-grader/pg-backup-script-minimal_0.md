```bash
#!/bin/bash
# /usr/local/bin/pg-backup.sh
# setup (root): install -m 755 pg-backup.sh /usr/local/bin/ ; install -d -o postgres -g postgres -m 700 /var/backups/pg
# cron (crontab -u postgres -e) — postgres user = peer auth, no password:
# 0 2 * * * /usr/local/bin/pg-backup.sh >> /var/backups/pg/cron.log 2>&1
# verify: sudo -u postgres /usr/local/bin/pg-backup.sh; ls -l /var/backups/pg; pg_restore -l /var/backups/pg/<db>.<date>.dump | head
# restore: createdb <db>; pg_restore -d <db> /var/backups/pg/<db>.<date>.dump ; roles first: psql -f globals.<date>.sql postgres
set -uo pipefail
D=/var/backups/pg
TS=$(date +%F)
fail=0
echo "$(date -Is) start"

# all dbs, skip templates + datallowconn=false
for db in $(psql -XAtc "select datname from pg_database where datallowconn and not datistemplate" postgres); do
  # write .tmp then mv — failed dump never looks good
  if pg_dump -Fc -f "$D/$db.$TS.dump.tmp" "$db"; then
    mv "$D/$db.$TS.dump.tmp" "$D/$db.$TS.dump"
    echo "$(date -Is) ok $db"
  else
    rm -f "$D/$db.$TS.dump.tmp"; fail=1
    echo "$(date -Is) FAIL $db"
  fi
done

# roles + tablespaces — pg_dump skips them, restore needs them
if pg_dumpall --globals-only -f "$D/globals.$TS.sql.tmp"; then
  mv "$D/globals.$TS.sql.tmp" "$D/globals.$TS.sql"
else
  rm -f "$D/globals.$TS.sql.tmp"; fail=1
  echo "$(date -Is) FAIL globals"
fi

# prune only if all ok — failed night must not eat old good backups
# keeps 7 newest days; scoped to own name patterns; dry-run: -delete -> -print
if [ "$fail" -eq 0 ]; then
  find "$D" -maxdepth 1 -type f \( -name '*.dump' -o -name 'globals.*.sql' \) -mtime +6 -delete
fi
echo "$(date -Is) done fail=$fail"
exit "$fail"
```

- skipped: alerting on non-zero exit, add when no one reads cron.log.
- skipped: offsite copy, add when the backups must survive loss of this host.
- skipped: db names with spaces or newlines, add when such names exist.