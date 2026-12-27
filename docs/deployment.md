# Deployment

The Compose file runs the whole system on one machine behind a TLS reverse proxy.

1. Install Docker, clone the repository and run `make setup`.
2. In `.env` set:
   - `ENVIRONMENT=production` (turns off `/docs`)
   - `COOKIE_SECURE=true`
   - `FRONTEND_URL=https://your-domain`
   - `SARVAM_API_KEY`
   - `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`, if people should be able to connect Google ([setup](google.md))
3. `docker compose up --build -d`. Migrations run before the API starts.
4. Point the proxy at `127.0.0.1:3000`. That is the only port the public needs: Next.js forwards `/api` to the
   backend over the private network. For example, with Caddy:

   ```
   your-domain {
     reverse_proxy 127.0.0.1:3000
   }
   ```

HTTPS is required, not optional: browsers only allow the microphone on secure origins (`localhost` is exempt).
The proxy also has to pass on WebSockets, for the words that appear while someone speaks. Caddy does so by itself; nginx needs its
`Upgrade` and `Connection` headers set. Without them voice still works, but the words only appear afterwards.

Allow at least 120 seconds for proxy timeouts, because planning makes several model calls.

## Operating

- **Health:** `GET /api/v1/health/ready` checks PostgreSQL and Redis.
- **Logs:** JSON on stdout. Search by `request_id`. `sarvam call` lines carry latency and outcome.
- **Scaling:** run more `backend` or `worker` replicas freely, but exactly one `beat`.
- **Backups:** `docker compose exec db pg_dump -U doit doit > backup.sql`. Redis holds nothing that must survive.
- **Changing `JWT_SECRET_KEY`** signs everyone out and disconnects their Google accounts, whose tokens are encrypted with it.

On managed platforms, deploy the two Dockerfiles, run `alembic upgrade head` as a release step, and give the
frontend `BACKEND_INTERNAL_URL`.
