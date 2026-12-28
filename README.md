# NodePilot

Paid Bitcoin Core node monitoring SaaS.

## Repository layout
- `backend/`: FastAPI API, PostgreSQL/SQLAlchemy data layer, JWT authentication, organization tenancy, Razorpay subscriptions, encrypted RPC credentials and a separate polling worker.
- `frontend/`: Next.js dashboard with registration, login, paid-plan checkout, node onboarding and 24-hour metrics history.
- `.github/workflows/nodepilot-ci.yml`: backend and frontend CI.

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
Default polling interval is 60 seconds; configure `NODE_POLL_INTERVAL_SECONDS` in the backend environment. The API also supports a manual node check. The dashboard refreshes node summaries and selected-node history every 30 seconds while open.

## Razorpay setup
1. Create three monthly INR Plans in Razorpay Dashboard matching the prices above.
2. Put each resulting plan ID into `RAZORPAY_PLAN_STARTER`, `RAZORPAY_PLAN_PRO` and `RAZORPAY_PLAN_BUSINESS`.
3. Configure API key ID and secret, plus a webhook secret.
4. Subscribe the webhook endpoint to the subscription lifecycle events listed below: `subscription.activated`, `subscription.charged`, `subscription.authenticated`, `subscription.pending`, `subscription.halted`, `subscription.paused`, `subscription.resumed`, `subscription.cancelled`, `subscription.completed` and `subscription.updated`.
5. Set the webhook URL to `https://YOUR_API_HOST/api/v1/billing/webhook`.
6. Configure `NEXT_PUBLIC_API_URL` on the frontend and `FRONTEND_ORIGIN` on the backend.

Never activate paid access from a browser redirect alone. Razorpay subscription webhooks are authoritative for subscription state.

## Local development
Backend:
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
Deploy the frontend, API, and worker as separate services. Use managed PostgreSQL, TLS, a secret manager, private service-to-database networking, encrypted backups, structured logs and monitoring. Apply egress firewall rules before enabling customer-supplied RPC endpoints. Keep Bitcoin Core RPC inaccessible from the public internet except through an approved HTTPS gateway with read-only credentials.

## Security / MVP boundaries
- Node RPC credentials are encrypted at rest using Fernet and are never returned by the API.
- Node endpoints are organization-scoped and node limits are enforced from the paid plan.
- RPC method allowlist is read-only; redirects are disabled; TLS certificate verification is enabled; environment proxy settings are ignored.
- Hostname resolution rejects private/reserved targets. Because DNS can change between validation and connection, cloud egress controls are still mandatory.
- Plan catalogue is seeded at backend startup; Razorpay webhooks persist and deduplicate subscription lifecycle events.
- Wallet seeds/private keys and spending permissions are not supported.

This is an MVP, not a production-certified service. Before launch complete DNS-pinned egress or a customer-side agent, rate limiting, refresh-token rotation, email verification/reset, audit logs, migrations, billing reconciliation, broader integration tests, uptime/alerting, backups and security review. Use Razorpay test mode and non-production Bitcoin nodes for initial validation.
