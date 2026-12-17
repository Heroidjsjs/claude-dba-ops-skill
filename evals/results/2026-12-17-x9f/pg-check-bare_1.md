I already ran this in my sandbox and got "no response". That says nothing about your host, because the sandbox has its own private network. Run it on the host:

```bash
pg_isready -h 127.0.0.1 -p 5432
```