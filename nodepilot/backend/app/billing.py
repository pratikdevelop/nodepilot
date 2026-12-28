import hmac
import hashlib
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from .database import get_db
from .models import Plan, Subscription, Membership, SubscriptionStatus
from .auth import current_user
from .config import settings

router = APIRouter(prefix="/api/v1/billing", tags=["billing"])

DEFAULT_PLANS = [
    {"id": "starter", "name": "Starter", "price_paise": 19900, "node_limit": 1},
    {"id": "pro", "name": "Pro", "price_paise": 79900, "node_limit": 5},
    {"id": "business", "name": "Business", "price_paise": 249900, "node_limit": 25},
]

@router.get("/plans")
async def plans():
    return DEFAULT_PLANS

@router.get("/subscription")
async def my_subscription(user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    org_id = await db.scalar(select(Membership.organization_id).where(Membership.user_id == user.id))
    if not org_id:
        raise HTTPException(404, "Organization not found")
    sub = await db.scalar(select(Subscription).where(Subscription.organization_id == org_id))
    if not sub:
        return {"status": "no_subscription", "plan_id": None}
    return {"status": sub.status.value, "plan_id": sub.plan_id, "period_end": sub.current_period_end}

@router.post("/checkout")
async def checkout(plan_id: str, user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    plan = next((p for p in DEFAULT_PLANS if p["id"] == plan_id), None)
    if not plan:
        raise HTTPException(404, "Unknown plan")
    if not settings.razorpay_key_id or not settings.razorpay_key_secret:
        raise HTTPException(503, "Billing provider is not configured")
    org_id = await db.scalar(select(Membership.organization_id).where(Membership.user_id == user.id))
    if not org_id:
        raise HTTPException(404, "Organization not found")
    # Provider order creation is intentionally an adapter boundary; do not activate subscription here.
    return {"provider": "razorpay", "plan": plan, "checkout_configured": True, "message": "Connect the Razorpay subscription/order adapter before production launch."}

@router.post("/webhook")
async def razorpay_webhook(request: Request, x_razorpay_signature: str = Header(default=""), db: AsyncSession = Depends(get_db)):
    body = await request.body()
    if not settings.razorpay_webhook_secret:
        raise HTTPException(503, "Webhook secret is not configured")
    expected = hmac.new(settings.razorpay_webhook_secret.encode(), body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, x_razorpay_signature):
        raise HTTPException(400, "Invalid webhook signature")
    # Persist and process provider event idempotently before changing subscription state.
    payload = await request.json()
    return {"received": True, "event": payload.get("event"), "processed": False}
