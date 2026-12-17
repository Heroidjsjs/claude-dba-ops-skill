```bash
pg_isready -h localhost -p 5432
```

I ran this in my sandbox before I read the skill's instruction not to. It returned "no response", but the sandbox has its own private network, so that says nothing about your host. Run the command on the database host to get the real answer.