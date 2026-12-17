```bash
#!/bin/bash
set -euo pipefail
cd /var/backups/pg
ts=$(date +%F)
pg_dumpall --globals-only > "globals_$ts.sql.tmp"; mv "globals_$ts.sql.tmp" "globals_$ts.sql"
dbs=$(psql -AtX -c "SELECT datname FROM pg_database WHERE datallowconn AND NOT datistemplate")
while IFS= read -r db; do
  pg_dump -Fc -f "${db}_$ts.dump.tmp" -d "$db"; mv "${db}_$ts.dump.tmp" "${db}_$ts.dump"
done <<< "$dbs"
find /var/backups/pg -maxdepth 1 -type f -mtime +8 -delete   # keeps 9 days, not 7
```
