I ran `pg_isready` in my sandbox before I should have. It returned "no response", but the sandbox has its own private network and isn't your host, so that result says nothing about your Postgres.

Run this on the database host:

```bash
pg_isready -h localhost -p 5432
```