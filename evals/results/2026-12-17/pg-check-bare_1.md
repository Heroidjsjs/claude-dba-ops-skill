Postgres isn't accepting connections on 5432 from inside the sandbox. `pg_isready` reported "no response", and a raw TCP connect to 127.0.0.1:5432 was refused.

This result doesn't prove Postgres is down. Each sandboxed command has its own private network, so a server running on the host or in another container would also be refused. To check the server itself, run `pg_isready -h localhost -p 5432` or `ss -ltnp | grep 5432` in your own terminal, outside the sandbox.

If it is down on the host, I can help look at the service status and logs. That would probably need a command run outside the sandbox.