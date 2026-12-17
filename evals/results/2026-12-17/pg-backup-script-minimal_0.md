```bash
#!/bin/bash
# /usr/local/bin/pg-backup.sh — chmod 750, owner postgres
# setup (root): install -d -o postgres -g postgres -m 750 /var/backups/pg
# cron (sudo -u postgres crontab -e):
#   0 2 * * * /usr/local/bin/pg-backup.sh >> /var/log/pg-backup.log 2>&1
# peer auth via local socket as postgres. no password needed.
# restore: pg_restore -d NEWDB /var/backups/pg/DB_DATE.dump
# retention dry-run: swap -delete for -print
set -uo pipefail
D=/var/backups/pg
TS=$(date +%F)
fail=0
echo "$(date -Is) start"

# non-template, connectable DBs only
for db in $(psql -XAtc "select datname from pg_database where not datistemplate and datallowconn"); do
  # .tmp then mv — failed dump never looks good
  if pg_dump -Fc -f "$D/$db"_"$TS".dump.tmp "$db"; then
    mv "$D/$db"_"$TS".dump.tmp "$D/$db"_"$TS".dump
  else
    echo "FAIL $db"; rm -f "$D/$db"_"$TS".dump.tmp; fail=1
  fi
done

# roles/tablespaces — pg_dump skips them, restore needs them
if pg_dumpall --globals-only -f "$D/globals_$TS.sql.tmp"; then
  mv "$D/globals_$TS.sql.tmp" "$D/globals_$TS.sql"
else
  echo "FAIL globals"; rm -f "$D/globals_$TS.sql.tmp"; fail=1
fi

# prune only if all ok — bad night must not eat last good backups
# -mtime +6 = age >=7d, leaves 7 nightly copies
if [ $fail -eq 0 ]; then
  find "$D" -maxdepth 1 -type f \( -name '*.dump' -o -name 'globals_*.sql' \) -mtime +6 -delete
fi
# stale .tmp from killed run
find "$D" -maxdepth 1 -name '*.tmp' -mmin +1440 -delete

echo "$(date -Is) done fail=$fail"
exit $fail
```

Cron line (in the `postgres` user's crontab):

```
0 2 * * * /usr/local/bin/pg-backup.sh >> /var/log/pg-backup.log 2>&1
```

- skipped: off-host copy, add when the disk shares a failure domain with the server.
- skipped: failure alerting, add when nobody reads the log. Cron `MAILTO` or a monitoring hook on the nonzero exit would cover it.
- skipped: log rotation for `/var/log/pg-backup.log`, add a logrotate stanza when it grows. The `postgres` user also needs write access to that file.