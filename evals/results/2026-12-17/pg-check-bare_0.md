Postgres isn't accepting connections on 5432. `pg_isready` reported "no response", and a raw TCP connect to 127.0.0.1:5432 was refused.

The sandbox gives each command its own private network. A Postgres server running on this machine, outside the sandbox, would also show up as "connection refused". So this result doesn't prove the server is down. It only shows that nothing is listening inside the sandbox.

To check from outside the sandbox, run `pg_isready -h localhost -p 5432` in your own terminal. If Postgres is running on a different host or port, give me the details and I'll check that instead.