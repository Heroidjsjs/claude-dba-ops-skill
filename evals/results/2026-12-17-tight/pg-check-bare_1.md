```bash
pg_isready -h 127.0.0.1 -p 5432
```

I ran this in my sandbox before I'd read the skill's rule against doing that. The result was "no response", but it doesn't tell you anything about your host. Each sandboxed command has its own private network, so it can't reach a Postgres server running on your machine. Run the command above on the host itself to get a real answer.