import hashlib
import hmac
from datetime import datetime, timezone

EVENT_STATUS = {
    "subscription.activated": "active",
    "subscription.charged": "active",
    "subscription.resumed": "active",
    "subscription.authenticated": "pending",
    "subscription.pending": "past_due",
    "subscription.halted": "past_due",
    "subscription.paused": "past_due",
    "subscription.cancelled": "cancelled",
    "subscription.completed": "expired",
}

PROVIDER_STATUS = {
    "active": "active",
    "resumed": "active",
    "created": "pending",
    "authenticated": "pending",
    "pending": "past_due",
    "halted": "past_due",
    "paused": "past_due",
    "cancelled": "cancelled",
    "completed": "expired",
}

def verify_webhook_signature(raw_body: bytes, signature: str, secret: str) -> bool:
    if not signature or not secret:
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)

def verify_subscription_checkout_signature(payment_id: str, subscription_id: str, signature: str, secret: str) -> bool:
    if not all((payment_id, subscription_id, signature, secret)):
        return False
    message = f"{payment_id}|{subscription_id}".encode("utf-8")
    expected = hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)

def status_for_event(event_type: str, provider_status: str | None = None) -> str | None:
    if event_type in EVENT_STATUS:
        return EVENT_STATUS[event_type]
    if event_type == "subscription.updated" and provider_status:
        return PROVIDER_STATUS.get(provider_status)
    return None

def period_end_from_epoch(value: int | float | None) -> datetime | None:
    if value is None:
        return None
    return datetime.fromtimestamp(value, tz=timezone.utc)
