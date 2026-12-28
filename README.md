# NodePilot

Paid Bitcoin Core node monitoring SaaS.

## Repository layout
- `backend/`: FastAPI API, PostgreSQL/SQLAlchemy data layer, JWT authentication, organization tenancy, Razorpay subscriptions, encrypted RPC credentials and a separate polling worker.
- `frontend/`: Next.js dashboard with registration, login, paid-plan checkout, node onboarding and 24-hour metrics history.

## Paid plans (no free tier)
- Starter: ₹199/month, 1 node
- Pro: ₹799/month, 5 nodes
- Business: ₹2,499/month, 25 nodes

These prices are initial pricing hypotheses and should be validated with paying customers.

## Bitcoin Core node requirements
NodePilot connects using read-only Bitcoin Core JSON-RPC methods only: `getblockchaininfo`, `getnetworkinfo` and `getpeerinfo`.
- Configure a dedicated read-only RPC user/password for NodePilot.
- Put the RPC endpoint behind HTTPS with a valid certificate. Bitcoin Core's native RPC listener should not be exposed directly to the public internet.
- Use a public DNS hostname reachable from the NodePilot worker. The current cloud connector rejects HTTP, localhost, private, loopback, link-local and reserved destinations.
- Restrict the worker's outbound network at the cloud firewall to the customer RPC destinations and ports you have approved. DNS validation in the application is an additional guard, not a substitute for network egress filtering or DNS-rebinding protection.
- Never use wallet spending methods or send wallet seeds/private keys to NodePilot.

## Background polling
Run the worker as a separate process/service alongside the API:
```bash
cd backend
python -m app.worker
```
Default polling interval is 60 seconds; configure `NODE_POLL_INTERVAL_SECONDS` (minimum 30 seconds). Snapshot history is retained for 30 days by default; configure `NODE_SNAPSHOT_RETENTION_DAYS` (minimum effective one day).

## Supabase database

NodePilot uses the existing Supabase project `nodepilot` (PostgreSQL) as its database. NodePilot tables are isolated in the private `nodepilot` schema; the existing `public` schema and its tables are not modified.

- Supabase project ref: `crnwvwyudgjhbyjossdv`
- Supabase region: `us-east-1`
- Migration: `supabase/migrations/20261228085510_create_nodepilot_schema.sql`
- Database schema: `nodepilot`
- NodePilot connects directly to PostgreSQL through SQLAlchemy/asyncpg. Supabase Auth and the Data API are not used for NodePilot sign-in; existing FastAPI JWT authentication remains in place.
- The `nodepilot` schema has RLS enabled on all eight tables and no grants or policies for `anon`, `authenticated`, or `service_role`. Only the trusted backend database role should connect to it.

For Render, use the **shared Session pooler** connection string from Supabase Dashboard → Connect → Session pooler. Render services use IPv4 networking, and Supabase documents Session mode as the pooled IPv4 option for persistent backends. Keep port `5432`; copy the exact pooler hostname and username from the dashboard (do not construct the pooler hostname). Set `DATABASE_SSL=true`.

Set `DATABASE_URL` only in Render's private environment variables. It contains the database password. Never commit it, put it in a `NEXT_PUBLIC_*` variable, or expose it in the browser.

The backend uses a small SQLAlchemy pool (`DATABASE_POOL_SIZE=3`, `DATABASE_MAX_OVERFLOW=2`) and `search_path=nodepilot,public`. Run the Supabase migration before starting the API; application startup verifies that `nodepilot.users` exists and does not create schema objects automatically.

## Razorpay setup
1. Create three monthly INR Plans in Razorpay Dashboard matching the prices above.
2. Put each resulting plan ID into `RAZORPAY_PLAN_STARTER`, `RAZORPAY_PLAN_PRO` and `RAZORPAY_PLAN_BUSINESS`.
3. Configure API key ID and secret, plus a webhook secret.
4. Subscribe the webhook endpoint to the subscription lifecycle events listed below: `subscription.activated`, `subscription.charged`, `subscription.authenticated`, `subscription.pending`, `subscription.halted`, `subscription.paused`, `subscription.resumed`, `subscription.cancelled`, `subscription.completed` and `subscription.updated`.
5. Set the webhook URL to `https://YOUR_API_HOST/api/v1/billing/webhook`.
6. Configure `NEXT_PUBLIC_API_URL` on the frontend and `FRONTEND_ORIGIN` on the backend.

Never activate paid access from a browser redirect alone. Razorpay subscription webhooks are authoritative for subscription state.

## Local development
Backend (ensure the target Postgres database has the NodePilot migration applied before starting the API):
```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```
Run the polling worker in another terminal using the worker command above.

Frontend:
```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev
```
Set `NEXT_PUBLIC_API_URL=http://localhost:8000` in `frontend/.env.local`.

## Cloud deployment
Deploy the frontend, API, and worker as separate services. This project uses Supabase PostgreSQL for the application database. Keep the session-pooler connection string server-side in Render, use TLS, a secret manager, encrypted backups, structured logs and monitoring. Apply egress firewall rules before enabling customer-supplied RPC endpoints. Keep Bitcoin Core RPC inaccessible from the public internet except through an approved HTTPS gateway with read-only credentials.

## Preview deployment (Vercel + Render)

The root `render.yaml` creates a temporary FastAPI preview service. It connects to the existing Supabase project above; it does not create a second database. The manifest is set to the Virginia region to keep the API near the Supabase US East database.

### Render API

1. Connect this repository to Render and create a Blueprint from branch `feat/supabase-database`.
2. Render creates the API service in Virginia and generates `JWT_SECRET` and `CREDENTIAL_ENCRYPTION_KEY`.
3. Copy the **Session pooler** connection string from Supabase Dashboard → Connect. Use the exact pooler hostname and username shown there, port `5432`, and your database password.
4. Paste the full connection string into the Render `DATABASE_URL` secret field. Keep `DATABASE_SSL=true`; leave the pool settings at 3 and 2 for this preview.
5. After deployment, open the Render API `/health` URL. It checks both Postgres availability and the existence of the NodePilot schema.
6. Keep `FRONTEND_ORIGIN` as localhost until the Vercel preview URL is known.

### Vercel frontend

1. Import `pratikdevelop/nodepilot` into Vercel.
2. Set Root Directory to `frontend`; use the default Next.js framework, install command and build command.
3. Deploy branch `feat/supabase-database` as a preview.
4. Set `NEXT_PUBLIC_API_URL` to the Render API URL and redeploy the preview.
5. Set Render's `FRONTEND_ORIGIN` to the exact Vercel preview origin (scheme and hostname only).

### Preview limitations

- Render's free web service can sleep when idle; the first request after inactivity may be slow.
- The background polling worker is not included in this free preview. Manual checks work; continuous monitoring needs a separately billed background worker running `python -m app.worker`.
- Razorpay checkout needs test API keys, webhook secret and test plan IDs. Without them, subscriptions cannot be activated and node onboarding remains blocked.
- Do not add a real Bitcoin node until the worker's cloud egress network controls are configured. Use non-production nodes and read-only RPC credentials only.
- The Render Blueprint has automatic deployment disabled; deploy manually while testing.

## Security / MVP boundaries
- Node RPC credentials are encrypted at rest using Fernet and are never returned by the API.
- Node endpoints are organization-scoped and node limits are enforced from the paid plan.
- RPC method allowlist is read-only; redirects are disabled; TLS certificate verification is enabled; environment proxy settings are ignored.
- Hostname resolution rejects private/reserved targets. Because DNS can change between validation and connection, cloud egress controls are still mandatory.
- Plan catalogue is seeded at backend startup; Razorpay webhooks persist and deduplicate subscription lifecycle events.
- Wallet seeds/private keys and spending permissions are not supported.

This is an MVP, not a production-certified service. Before launch complete DNS-pinned egress or a customer-side agent, rate limiting, refresh-token rotation, email verification/reset, audit logs, migrations, billing reconciliation, broader integration tests, uptime/alerting, backups and security review. Use Razorpay test mode and non-production Bitcoin nodes for initial validation.
