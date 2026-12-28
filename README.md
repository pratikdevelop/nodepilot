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

## Legacy public-schema cleanup

Removed four unused legacy social-app tables from the existing Supabase `public` schema: `snaps`, `snap_likes`, `messages`, and `notifications`. The tables had zero rows when inspected. This cleanup is recorded in migration `20261228091626_drop_unused_legacy_public_tables.sql`.

Kept `public.profiles` and `public.handle_new_user()`: the table contains an existing profile record and the `auth.users` signup trigger uses that function to create profiles. Removing them without an explicit decision would break that existing Supabase Auth signup hook. The PostgreSQL `public` schema itself is also retained; NodePilot's own database remains isolated in `nodepilot`.

## Preview mock billing (no Razorpay account required)

The Render preview service uses `APP_ENV=preview` and `BILLING_MODE=mock` so the complete application flow can be tested before Razorpay plans exist.

- The dashboard labels this clearly as **DEMO BILLING · NO REAL PAYMENT**.
- Selecting Starter, Pro or Business creates an internal `provider=mock` subscription, marks it active for 30 days and unlocks that plan's node limit.
- No Razorpay API request, payment, checkout signature or webhook is generated.
- In preview mode, users can switch demo plans to test different node limits.
- Mock subscriptions stop granting access when mock mode is disabled or their 30-day period expires.
- Mock billing is enabled only when `BILLING_MODE=mock` and `APP_ENV` is `development`, `test` or `preview`. In production, set `APP_ENV=production` and `BILLING_MODE=razorpay`. The node API rejects mock subscriptions when mock mode is disabled.

### Detailed preview test flow

Set the API base URL (use the deployed Render URL):

```bash
export API="https://nodepilot-oim6.onrender.com"
```

1. **Check service and billing mode**
   - Open `$API/health`; expect HTTP 200 and `"status":"ok"`.
   - Run `curl -s "$API/api/v1/billing/config"`; expect `{"mode":"mock","demo_mode":true}`.
   - Run `curl -s "$API/api/v1/billing/plans"`; expect Starter (₹199, 1 node), Pro (₹799, 5 nodes), Business (₹2,499, 25 nodes).

2. **Register a new test workspace**
   ```bash
   curl -s -X POST "$API/api/v1/auth/register" \
     -H "Content-Type: application/json" \
     -d '{"email":"demo+one@example.com","password":"ChangeThis-Demo-123!","organization_name":"NodePilot Demo"}'
   ```
   Use a unique email each time. Copy the returned `access_token` into a shell variable:
   ```bash
   export TOKEN="<access_token>"
   ```
   For an existing test user, call `POST /api/v1/auth/login` with its email and password instead.

3. **Check the initial subscription**
   ```bash
   curl -s "$API/api/v1/billing/subscription" \
     -H "Authorization: Bearer $TOKEN"
   ```
   Expect `status=no_subscription` and `plan_id=null`.

4. **Activate a demo plan (no payment)**
   ```bash
   curl -s -X POST "$API/api/v1/billing/checkout" \
     -H "Authorization: Bearer $TOKEN" \
     -H "Content-Type: application/json" \
     -d '{"plan_id":"starter"}'
   ```
   Expect `provider=mock`, `checkout_mode=mock`, `subscription_status=active`, and a message stating no payment was processed. The dashboard should show the demo billing notice and Starter as the active plan.

5. **Verify subscription and node allowance**
   - Call `GET /api/v1/billing/subscription` again; expect `status=active`, `plan_id=starter`, `node_limit=1`, and a period end about 30 days in the future.
   - Call `GET /api/v1/nodes`; expect an empty list for a new workspace.
   - Switch to Pro or Business from the dashboard, or repeat the checkout request with `{"plan_id":"pro"}`; the demo plan should change and the allowance should become 5. Switching plans does not charge money.

6. **Test the paid-plan gate with a second account**
   - Register/login with another test account and do not activate a plan.
   - A node creation attempt with a valid request body should be rejected with HTTP 402 before the RPC endpoint is contacted.
   - The first account's subscription and nodes must not be visible to the second account.

7. **Test Bitcoin node onboarding with a real test node**
   - Use a Bitcoin Core testnet or regtest node behind a publicly reachable HTTPS reverse proxy with a valid TLS certificate and a dedicated read-only RPC user.
   - Submit its HTTPS RPC URL, RPC username and password in the dashboard. Expect the API to test read-only RPC access, save the node and its first snapshot, and return HTTP 201.
   - Do not use fake credentials or expose Bitcoin Core's native RPC port. The cloud API rejects localhost/private destinations, so a local-only `127.0.0.1` endpoint will not work from Render.

8. **Test monitoring and history**
   - Click **Check now**. Expect a successful result and a new snapshot.
   - Call `GET /api/v1/nodes/<NODE_ID>/metrics?hours=24`; expect the saved sample(s).
   - Refresh the dashboard; confirm node count, chain, block height, peer count and last sample are shown.

9. **Test node limits and deletion**
   - With Starter, add one node; attempting a second valid node should return HTTP 403 because the plan allows one node.
   - Switch to Pro and verify that the allowance shown becomes five nodes.
   - Remove the test node and confirm it disappears from the dashboard and node list.

10. **Test authentication boundaries**
    - Call `GET /api/v1/billing/subscription` and `GET /api/v1/nodes` without an Authorization header; expect HTTP 401.
    - Confirm that one organization cannot read or delete another organization's nodes by using a node ID from a different test account.

Do not enter real customer RPC credentials during preview testing. Mock billing tests only the subscription gate; Bitcoin node monitoring still requires a real, controlled test Bitcoin Core endpoint.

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

## Environment variables and deployment (Vercel + Render)

### Vercel frontend

Set the Vercel project's Root Directory to `frontend`.

Required environment variable (select **Preview** and **Production**; add Development too if using Vercel CLI):

```dotenv
NEXT_PUBLIC_API_URL=https://<your-render-api>.onrender.com
```

The frontend source currently reads only `NEXT_PUBLIC_API_URL`. It calls the NodePilot FastAPI backend; it does not use Supabase JS or Supabase Auth, so do **not** add Supabase service-role, database-password, or anon keys to Vercel.

After changing this variable, redeploy the Vercel project because Next.js reads `NEXT_PUBLIC_*` variables during the build. See [Vercel environment variable documentation](https://vercel.com/docs/environment-variables).

### Render backend

Set the Render service Root Directory to `backend`; build command `pip install -r requirements.txt`; start command `uvicorn app.main:app --host 0.0.0.0 --port $PORT`; health check path `/health`.

Required variables:

```dotenv
APP_ENV=preview

# Paste the exact Supabase Connect -> Session pooler URI.
# It includes the DB password. Do not commit it or send it to the browser.
DATABASE_URL=postgresql://postgres.crnwvwyudgjhbyjossdv:<DB_PASSWORD>@<SESSION_POOLER_HOST_FROM_SUPABASE_CONNECT>:5432/postgres
DATABASE_SSL=true
DATABASE_POOL_SIZE=3
DATABASE_MAX_OVERFLOW=2

# Render Blueprint generates this independent 256-bit secret.
JWT_SECRET=<RENDER_GENERATED_SECRET>
JWT_ALGORITHM=HS256
ACCESS_TOKEN_MINUTES=30
CREDENTIAL_ENCRYPTION_KEY=<RENDER_GENERATED_FERNET_COMPATIBLE_BASE64_KEY>

# Exact Vercel origin(s), comma-separated if using preview + production.
FRONTEND_ORIGIN=https://<your-vercel-domain>

NODE_POLL_INTERVAL_SECONDS=60
NODE_SNAPSHOT_RETENTION_DAYS=30
```

Notes:
- Supabase Connect should be set to **Session pooler** (port 5432). Copy its hostname and username exactly from the dashboard; do not guess the pooler host. The backend normalizes `postgresql://` to SQLAlchemy's asyncpg driver.
- If the copied URL contains `sslmode=require`, the backend strips that libpq option and uses `DATABASE_SSL=true` for asyncpg.
- Render's `generateValue: true` creates a Base64-encoded 256-bit value, which is compatible with Fernet when the complete value is preserved. `CREDENTIAL_ENCRYPTION_KEY` must be the full value (including trailing `=` padding, if present), with no added quotes or whitespace. Keep it unchanged across deploys; previously stored RPC passwords cannot be decrypted with a different key.
- For local development or a manually created Render service, generate a Fernet key with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` from the backend virtual environment. Generate a separate strong `JWT_SECRET` (for example, `python -c "import secrets; print(secrets.token_urlsafe(48))"`).

If the API exits with `Fernet key must be 32 url-safe base64-encoded bytes` or `Incorrect padding`, the configured `CREDENTIAL_ENCRYPTION_KEY` is malformed or truncated. In Render → service → Environment, restore the original valid key if one was used before. Otherwise, generate a key with the command above, paste the complete output as the value (without quotes), save, and redeploy. Do not rotate this key after any node RPC password has been encrypted unless you have a migration plan; existing ciphertext requires the original key.
- URL-encode special characters in the database password if you manually construct a PostgreSQL connection URI; safest is to copy the full Session pooler URI from Supabase Connect.
- Keep all the above values in Render's secret/environment settings, not in GitHub. Never prefix backend secrets with `NEXT_PUBLIC_`.

### Razorpay (only when enabling subscription checkout)

These variables are optional for API startup but required for real subscription checkout/webhooks. Use Razorpay **Test Mode** first:

```dotenv
RAZORPAY_KEY_ID=<RAZORPAY_TEST_KEY_ID>
RAZORPAY_KEY_SECRET=<RAZORPAY_TEST_KEY_SECRET>
RAZORPAY_WEBHOOK_SECRET=<YOUR_RAZORPAY_WEBHOOK_SIGNING_SECRET>
RAZORPAY_PLAN_STARTER=<RAZORPAY_STARTER_MONTHLY_PLAN_ID>
RAZORPAY_PLAN_PRO=<RAZORPAY_PRO_MONTHLY_PLAN_ID>
RAZORPAY_PLAN_BUSINESS=<RAZORPAY_BUSINESS_MONTHLY_PLAN_ID>
RAZORPAY_SUBSCRIPTION_TOTAL_COUNT=1200
```

Create the three monthly plans in the Razorpay dashboard with the configured prices (Starter ₹199, Pro ₹799, Business ₹2,499). Add the same webhook secret to Render and configure the Razorpay webhook URL as `https://<your-render-api>.onrender.com/api/v1/billing/webhook`.

### Render Blueprint

The root `render.yaml` provisions only the API service; it does not create another database because NodePilot uses the existing Supabase project. The Blueprint generates `JWT_SECRET` and `CREDENTIAL_ENCRYPTION_KEY`, and the database URI is entered as a secret. If a Render service already exists, add new or changed secrets manually in its Environment page; Render Blueprint `sync: false` values are prompted only on initial creation. See [Render Blueprint environment variable documentation](https://render.com/docs/blueprint-spec).

Automatic deploys remain disabled in the Blueprint. The Render API service is configured to deploy from `main`.

### Preview limitations

- Render's free web service can sleep when idle; the first request after inactivity may be slow.
- The background polling worker is not included in the preview. Manual node checks work; continuous monitoring needs a separately billed Render background worker running `python -m app.worker`.
- Until Razorpay Test Mode keys, plan IDs and webhook secret are configured, checkout returns a configuration error and node onboarding remains blocked by the paid-plan check.
- Do not add a real Bitcoin node until cloud egress controls are configured. Use non-production nodes and read-only RPC credentials only.

## Security / MVP boundaries
- Node RPC credentials are encrypted at rest using Fernet and are never returned by the API.
- Node endpoints are organization-scoped and node limits are enforced from the paid plan.
- RPC method allowlist is read-only; redirects are disabled; TLS certificate verification is enabled; environment proxy settings are ignored.
- Hostname resolution rejects private/reserved targets. Because DNS can change between validation and connection, cloud egress controls are still mandatory.
- Plan catalogue is seeded at backend startup; Razorpay webhooks persist and deduplicate subscription lifecycle events.
- Wallet seeds/private keys and spending permissions are not supported.

This is an MVP, not a production-certified service. Before launch complete DNS-pinned egress or a customer-side agent, rate limiting, refresh-token rotation, email verification/reset, audit logs, migrations, billing reconciliation, broader integration tests, uptime/alerting, backups and security review. Use Razorpay test mode and non-production Bitcoin nodes for initial validation.
