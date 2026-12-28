import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, Header, HTTPException, Request
import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from .database import get_db
from .models import Plan, Subscription, Membership, SubscriptionStatus, WebhookEvent
from .auth import current_user
from .config import settings
from .schemas import PlanCheckoutIn, SubscriptionPaymentVerificationIn
from .billing_utils import (
    period_end_from_epoch,
    status_for_event,
    verify_subscription_checkout_signature,
    verify_webhook_signature,
)

router = APIRouter(prefix="/api/v1/billing", tags=["billing"])

DEFAULT_PLANS = [
    {"id": "starter", "name": "Starter", "price_paise": 19900, "node_limit": 1, "interval": "month"},
    {"id": "pro", "name": "Pro", "price_paise": 79900, "node_limit": 5, "interval": "month"},
    {"id": "business", "name": "Business", "price_paise": 249900, "node_limit": 25, "interval": "month"},
]

RAZORPAY_PLAN_SETTINGS = {
    "starter": "razorpay_plan_starter",
    "pro": "razorpay_plan_pro",
    "business": "razorpay_plan_business",
}

async def seed_plan_catalog(db: AsyncSession) -> None:
    for item in DEFAULT_PLANS:
        plan = await db.get(Plan, item["id"])
        if plan is None:
            db.add(Plan(**item, is_active=True))
        else:
            plan.name = item["name"]
            plan.price_paise = item["price_paise"]
            plan.node_limit = item["node_limit"]
            plan.interval = item["interval"]
            plan.is_active = True
    await db.commit()

async def organization_id_for(user, db: AsyncSession):
    return await db.scalar(
        select(Membership.organization_id).where(Membership.user_id == user.id)
    )

@router.get("/plans")
async def plans():
    return [
        {**item, "price_rupees": item["price_paise"] // 100, "currency": "INR"}
        for item in DEFAULT_PLANS
    ]

@router.get("/config")
async def billing_config():
    """Expose the active checkout mode without returning any payment credentials."""
    return {
        "mode": "mock" if settings.mock_billing_enabled else "razorpay",
        "demo_mode": settings.mock_billing_enabled,
    }

@router.get("/subscription")
async def my_subscription(user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    org_id = await organization_id_for(user, db)
    if not org_id:
        raise HTTPException(404, "Organization not found")
    sub = await db.scalar(
        select(Subscription).where(Subscription.organization_id == org_id)
    )
    if not sub:
        return {"status": "no_subscription", "plan_id": None, "current_period_end": None}
    plan = await db.get(Plan, sub.plan_id)
    effective_status = sub.status.value
    if sub.provider == "mock" and (
        not settings.mock_billing_enabled
        or sub.current_period_end is None
        or sub.current_period_end <= datetime.now(timezone.utc)
    ):
        effective_status = "expired"
    return {
        "status": effective_status,
        "plan_id": sub.plan_id,
        "plan_name": plan.name if plan else None,
        "node_limit": plan.node_limit if plan else 0,
        "current_period_end": sub.current_period_end.isoformat() if sub.current_period_end else None,
        "billing_provider": sub.provider,
    }

@router.post("/checkout")
async def checkout(body: PlanCheckoutIn, user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    plan_data = next((p for p in DEFAULT_PLANS if p["id"] == body.plan_id), None)
    if not plan_data:
        raise HTTPException(404, "Unknown plan")

    org_id = await organization_id_for(user, db)
    if not org_id:
        raise HTTPException(404, "Organization not found")

    sub = await db.scalar(
        select(Subscription).where(Subscription.organization_id == org_id)
    )

    if sub and sub.status == SubscriptionStatus.active and sub.provider != "mock":
        raise HTTPException(409, "Your organization already has an active subscription.")

    if settings.mock_billing_enabled:
        now = datetime.now(timezone.utc)
        if sub is None:
            sub = Subscription(
                organization_id=org_id,
                plan_id=body.plan_id,
                status=SubscriptionStatus.active,
                provider="mock",
            )
            db.add(sub)
        sub.plan_id = body.plan_id
        sub.status = SubscriptionStatus.active
        sub.provider = "mock"
        sub.provider_subscription_id = f"mock_{uuid.uuid4().hex}"
        sub.current_period_end = now + timedelta(days=30)
        sub.updated_at = now
        await db.commit()
        return {
            "provider": "mock",
            "checkout_mode": "mock",
            "subscription_id": sub.provider_subscription_id,
            "subscription_status": "active",
            "plan": plan_data,
            "message": "Demo subscription activated. No payment was processed.",
        }

    provider_plan_id = getattr(settings, RAZORPAY_PLAN_SETTINGS[body.plan_id])
    if not settings.razorpay_key_id or not settings.razorpay_key_secret or not provider_plan_id:
        raise HTTPException(
            503,
            "Razorpay is not fully configured. Add API keys and the matching Razorpay plan ID.",
        )

    if sub and sub.status == SubscriptionStatus.pending and sub.provider == "razorpay" and sub.provider_subscription_id:
        if sub.plan_id != body.plan_id:
            raise HTTPException(
                409,
                "A subscription checkout is already pending. Complete it before selecting another plan.",
            )
        return {
            "provider": "razorpay",
            "key_id": settings.razorpay_key_id,
            "subscription_id": sub.provider_subscription_id,
            "plan": plan_data,
            "reused_pending_checkout": True,
        }

    if sub is None:
        sub = Subscription(
            organization_id=org_id,
            plan_id=body.plan_id,
            status=SubscriptionStatus.pending,
            provider="razorpay",
        )
        db.add(sub)
        await db.flush()
    else:
        sub.plan_id = body.plan_id
        sub.status = SubscriptionStatus.pending
        sub.provider = "razorpay"
        sub.current_period_end = None

    request_payload = {
        "plan_id": provider_plan_id,
        "total_count": settings.razorpay_subscription_total_count,
        "customer_notify": 1,
        "notes": {
            "nodepilot_organization_id": str(org_id),
            "nodepilot_plan_id": body.plan_id,
        },
    }
    try:
        async with httpx.AsyncClient(
            timeout=20.0,
            auth=httpx.BasicAuth(settings.razorpay_key_id, settings.razorpay_key_secret),
        ) as client:
            response = await client.post(
                "https://api.razorpay.com/v1/subscriptions",
                json=request_payload,
            )
    except httpx.RequestError as exc:
        await db.rollback()
        raise HTTPException(502, "Could not reach the payment provider.") from exc

    if response.status_code >= 400:
        await db.rollback()
        raise HTTPException(502, "The payment provider could not create the subscription.")
    try:
        provider_data = response.json()
    except json.JSONDecodeError as exc:
        await db.rollback()
        raise HTTPException(502, "The payment provider returned an invalid response.") from exc

    provider_subscription_id = provider_data.get("id")
    if not provider_subscription_id:
        await db.rollback()
        raise HTTPException(502, "The payment provider response did not include a subscription ID.")

    sub.provider_subscription_id = provider_subscription_id
    await db.commit()
    return {
        "provider": "razorpay",
        "key_id": settings.razorpay_key_id,
        "subscription_id": provider_subscription_id,
        "plan": plan_data,
        "reused_pending_checkout": False,
    }

@router.post("/verify-checkout")
async def verify_checkout(
    body: SubscriptionPaymentVerificationIn,
    user=Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    org_id = await organization_id_for(user, db)
    sub = await db.scalar(
        select(Subscription).where(
            Subscription.organization_id == org_id,
            Subscription.provider == "razorpay",
            Subscription.provider_subscription_id == body.razorpay_subscription_id,
        )
    )
    if not sub:
        raise HTTPException(404, "Subscription checkout was not found for this organization.")
    if not verify_subscription_checkout_signature(
        body.razorpay_payment_id,
        sub.provider_subscription_id,
        body.razorpay_signature,
        settings.razorpay_key_secret,
    ):
        raise HTTPException(400, "Payment verification failed.")

    # Checkout signature confirms the callback. The webhook remains authoritative for activation.
    return {
        "verified": True,
        "subscription_status": sub.status.value,
        "activation_pending_webhook": sub.status != SubscriptionStatus.active,
    }

@router.post("/webhook")
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: str = Header(default=""),
    x_razorpay_event_id: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
):
    raw_body = await request.body()
    if not settings.razorpay_webhook_secret:
        raise HTTPException(503, "Webhook secret is not configured.")
    if not verify_webhook_signature(raw_body, x_razorpay_signature, settings.razorpay_webhook_secret):
        raise HTTPException(400, "Invalid webhook signature.")

    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise HTTPException(400, "Invalid webhook JSON.") from exc

    event_type = payload.get("event", "unknown")
    provider_event_id = x_razorpay_event_id or hashlib.sha256(raw_body).hexdigest()
    already_seen = await db.scalar(
        select(WebhookEvent.id).where(WebhookEvent.provider_event_id == provider_event_id)
    )
    if already_seen:
        return {"received": True, "duplicate": True, "processed": False}

    db.add(
        WebhookEvent(
            provider_event_id=provider_event_id,
            event_type=event_type,
            payload=payload,
        )
    )

    subscription_entity = (
        payload.get("payload", {})
        .get("subscription", {})
        .get("entity", {})
    )
    provider_subscription_id = subscription_entity.get("id")
    processed = False
    if provider_subscription_id:
        sub = await db.scalar(
            select(Subscription)
            .where(
                Subscription.provider == "razorpay",
                Subscription.provider_subscription_id == provider_subscription_id,
            )
            .with_for_update()
        )
        if sub:
            new_status = status_for_event(event_type, subscription_entity.get("status"))
            if new_status:
                sub.status = SubscriptionStatus(new_status)
                period_end = period_end_from_epoch(
                    subscription_entity.get("current_end") or subscription_entity.get("end_at")
                )
                if period_end:
                    sub.current_period_end = period_end
                processed = True

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        return {"received": True, "duplicate": True, "processed": False}

    return {"received": True, "duplicate": False, "processed": processed, "event": event_type}
