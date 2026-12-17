Postgres is not accepting connections on 5432. `pg_isready` reported "no response", and a raw TCP connect to 127.0.0.1:5432 was refused.

Each sandboxed command runs on its own private network, so this check can't see a server running on the host or in another container. A refusal here doesn't prove Postgres is down. It only proves nothing is listening inside the sandbox.

To check from outside the sandbox, run `pg_isready -h localhost -p 5432` in your own terminal. If Postgres is on another host or port, give me the details and I'll retry. Commands that connect to a server outside the sandbox would have to be listed in `sandbox.excludedCommands`, which is your decision to make.