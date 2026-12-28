# NodePilot

Paid Bitcoin Core node monitoring SaaS.

## Repository layout
- `backend/`: FastAPI API, PostgreSQL/SQLAlchemy data layer, JWT authentication, organization tenancy, paid subscriptions and encrypted node RPC credentials.
- `frontend/`: Next.js App Router console with registration, login, Razorpay plan checkout and node overview.
- `.github/workflows/nodepilot-ci.yml`: backend and frontend CI.

## Paid plans (no free tier)
- Starter: ₹199/month, 1 node
- Pro: ₹799/month, 5 nodes
- Business: ₹2,499/month, 25 nodes

These are initial pricing hypotheses and should be validated with paying customers.

## Razorpay setup
1. Create three monthly INR Plans in Razorpay Dashboard matching the prices above.
2. Put each resulting plan ID into `RAZORPAY_PLAN_STARTER`, `RAZORPAY_PLAN_PRO` and `RAZORPAY_PLAN_BUSINESS`.
3. Configure API key ID and secret, plus a webhook secret.
4. Subscribe the webhook endpoint to `subscription.activated`, `subscription.charged`, `subscription.authenticated`, `subscription.pending`, `subscription.halted`, `subscription.paused`, `subscription.resumed`, `subscription.cancelled`, `subscription.completed` and `subscription.updated`.
5. Set the webhook URL to `https://YOUR_API_HOST/api/v1/billing/webhook`.
6. Configure `NEXT_PUBLIC_API_URL` on the frontend and `FRONTEND_ORIGIN` on the backend.

Never activate paid access from a browser redirect alone. Razorpay subscription webhooks are authoritative for subscription state. The checkout callback is verified separately and does not itself activate the plan.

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

Frontend:
```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

Set `NEXT_PUBLIC_API_URL=http://localhost:8000` in `frontend/.env.local`.

## Cloud deployment
Deploy frontend and API as separate services. Use managed PostgreSQL, TLS, a secret manager, private network connectivity to Bitcoin Core nodes, encrypted backups, structured logs and monitoring. Never expose Bitcoin Core RPC publicly. Restrict RPC methods to read-only calls. Before connecting to customer-provided RPC endpoints, implement strict destination allowlists, private-address policy, DNS rebinding protection and controlled egress.

## Current status and security boundaries
- JWT access-token authentication and Argon2 password hashing.
- Organization-scoped node APIs and plan node limits.
- Node RPC passwords encrypted at rest using Fernet.
- Paid plan catalogue seeded on backend startup.
- Razorpay subscription creation, checkout signature verification, event persistence and idempotent webhook processing are implemented in the current scaffold.
- A plan remains pending until the provider sends an activation/charge webhook.
- Wallet seeds/private keys are never collected; the app must remain read-only.
- Do not commit API keys or secrets. Use your hosting provider's secret manager.

This remains an MVP, not a production-certified payment or security system. Before launch add refresh-token rotation, email verification, password reset, rate limits, audit logs, billing reconciliation, broader automated integration tests, RPC SSRF hardening, schema migration management and production observability. Test all payment flows using Razorpay test keys before accepting live payments.
