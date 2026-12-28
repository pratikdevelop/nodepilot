# NodePilot

Paid Bitcoin Core node monitoring SaaS. This application is isolated under `nodepilot/` so the existing mining-game project remains intact.

## Architecture
- `backend/`: FastAPI, PostgreSQL, SQLAlchemy, JWT access tokens, Argon2 password hashing, organization tenancy, encrypted node RPC credentials, plan and subscription domain.
- `frontend/`: Next.js App Router dashboard, login/register UI, pricing and node overview.
- Payments: Razorpay order/subscription adapter boundary and signature-verified webhook endpoint. Set live credentials only in the deployment secret manager.
- Background work: add a queue worker (Redis + Celery/Arq) for periodic node polling and notifications in the next phase.

## Plans (no free plan)
- Starter: ₹199/month, 1 node
- Pro: ₹799/month, 5 nodes
- Business: ₹2,499/month, 25 nodes

These are initial product hypotheses; validate pricing with customers before launch.

## Local development
Backend:
```bash
cd nodepilot/backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```
Frontend:
```bash
cd nodepilot/frontend
npm install
npm run dev
```
Set `NEXT_PUBLIC_API_URL=http://localhost:8000` in frontend env.

## Cloud deployment
Deploy frontend and API as separate services. Use managed PostgreSQL, TLS, secret manager, private network connectivity to Bitcoin Core nodes, backups, logs and monitoring. Never expose Bitcoin Core RPC publicly. Restrict RPC methods to read-only calls. The initial RPC connector must be hardened with destination allowlists, private-address policy, DNS rebinding protection and controlled egress before accepting arbitrary customer URLs.

## Security / current implementation boundaries
- JWT access token auth and Argon2 password hashing scaffold.
- Organization-scoped resources and plan limits.
- Node RPC passwords encrypted at rest using Fernet.
- Payment webhook signature verification scaffold.
- Never store wallet seeds/private keys or offer spending functionality.
- Do not treat a client-side plan selection as proof of payment; only verified provider webhooks can activate a paid subscription.
- Configure secrets through environment variables; do not commit real credentials.

This is an implementation scaffold, not a production-certified payment or security system. Before launch add refresh-token rotation, email verification, password reset, rate limits, audit logs, idempotent webhook persistence, billing reconciliation, robust SSRF controls, automated tests, and production observability.
