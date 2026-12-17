```bash
#!/bin/bash
set -euo pipefail
B=/var/backups/pg
ts=$(date +%F)
pg_dumpall --globals-only > "$B/globals_$ts.sql.tmp"; mv "$B/globals_$ts.sql.tmp" "$B/globals_$ts.sql"
dbs=$(psql -AtX -c "SELECT datname FROM pg_database WHERE datallowconn AND NOT datistemplate")
while IFS= read -r db; do
  mkdir -p "$B/$db"
  pg_dump -Fc -f "$B/$db/${db}_$ts.dump.tmp" -d "$db"; mv "$B/$db/${db}_$ts.dump.tmp" "$B/$db/${db}_$ts.dump"
done <<< "$dbs"
# BUG: only prunes globals; per-DB dumps grow forever
find "$B" -maxdepth 1 -name 'globals_*.sql' -mtime +6 -delete
```
