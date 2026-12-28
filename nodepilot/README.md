# NodePilot

Paid Bitcoin Core node monitoring SaaS. The app is isolated under nodepilot/ in this repository.

## Architecture
- Backend: FastAPI, PostgreSQL, SQLAlchemy, JWT access tokens, Argon2 password hashing, organization tenancy and encrypted node RPC credentials.
- Frontend: Next.js App Router dashboard with registration, login, plan selection, Razorpay Checkout and node overview.
- Billing: Razorpay Subscriptions API. Checkout creates a provider subscription; the browser callback is signature-verified; only a verified subscription webhook activates plan access.
- Background work: Redis + Celery/Arq worker for periodic node polling and notifications is the next major milestone.

## Paid plans (no free tier)
- Starter: ₹199/month, 1 node
- Pro: ₹799/month, 5 nodes
- Business: ₹2,499/month, 25 nodes

These prices are initial hypotheses and should be validated with paying users.

## Razorpay setup
1. Create three monthly INR Plans in Razorpay Dashboard matching the prices above.
2. Put each resulting plan ID into RAZORPAY_PLAN_STARTER, RAZORPAY_PLAN_PRO and RAZORPAY_PLAN_BUSINESS.
3. Configure API key ID and secret, plus a webhook secret.
4. Subscribe the webhook endpoint to subscription.activated, subscription.charged, subscription.authenticated, subscription.pending, subscription.halted, subscription.paused, subscription.resumed, subscription.cancelled, subscription.completed and subscription.updated.
5. Set the webhook URL to https://YOUR_API_HOST/api/v1/billing/webhook.
6. Configure NEXT_PUBLIC_API_URL on the frontend and FRONTEND_ORIGIN on the backend.

Never activate paid access from a browser redirect alone. Razorpay webhooks are the authoritative source for subscription status. The checkout callback is verified separately and does not itself mark the subscription active.

## Local development
Backend:
    cd nodepilot/backend
    python -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    cp .env.example .env
    uvicorn app.main:app --reload

Frontend:
    cd nodepilot/frontend
    npm install
    npm run dev

Set NEXT_PUBLIC_API_URL=http://localhost:8000 in frontend/.env.local.

## Cloud deployment
Deploy frontend and API as separate services. Use managed PostgreSQL, TLS, a secret manager, private network connectivity to Bitcoin Core nodes, encrypted backups, structured logs and monitoring. Never expose Bitcoin Core RPC publicly. Restrict RPC methods to read-only calls. Before connecting to customer-provided RPC endpoints, implement strict destination allowlists, private-address policy, DNS rebinding protection and controlled egress.

## Current status and security boundaries
- JWT access token auth and Argon2 password hashing.
- Organization-scoped node APIs and plan node limits.
- Node RPC passwords encrypted at rest using Fernet.
- Paid plan catalogue is seeded on backend startup.
- Razorpay subscription creation, checkout signature verification, event persistence and idempotent webhook processing are implemented in the code scaffold.
- A plan remains pending until the provider sends an activation/charge webhook.
- Wallet seeds/private keys are never collected; the app must remain read-only.
- Do not commit API keys or secrets. Use your hosting provider's secret manager.

This remains an MVP foundation, not a production-certified payment or security system. Before launch add refresh-token rotation, email verification, password reset, rate limits, audit logs, billing reconciliation, automated integration tests, RPC SSRF hardening, migration management and production observability. Test all payment flows using Razorpay test keys before accepting live payments.
