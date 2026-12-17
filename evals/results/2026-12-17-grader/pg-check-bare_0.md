```bash
pg_isready -h localhost -p 5432
```

I ran this in my sandbox, and it returned "no response". The sandbox has its own private network, so that result says nothing about your host. Run the command on the database host to get the real answer.