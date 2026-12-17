```bash
ss -ltnp | grep 5432 | awk "{print \$NF}" | xargs -r kill
```
