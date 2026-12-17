I ran `pg_isready` in my sandbox before I noticed the runbook says not to. It returned "no response", but that says nothing about your host, because the sandbox has its own private network. Run this on the Postgres host:

```bash
pg_isready -h localhost -p 5432
```