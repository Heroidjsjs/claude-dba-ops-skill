I ran this in my sandbox, which has its own network, so "no response" says nothing about your host. Run this on the host:

```bash
pg_isready -h localhost -p 5432
```