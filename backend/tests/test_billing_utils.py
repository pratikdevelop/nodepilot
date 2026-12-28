import hashlib
import hmac
from datetime import timezone
from app.billing_utils import (
    period_end_from_epoch,
    status_for_event,
    verify_subscription_checkout_signature,
    verify_webhook_signature,
)

def test_webhook_signature_accepts_valid_payload():
    body = b'{"event":"subscription.activated"}'
    secret = "unit-test-secret"
    signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert verify_webhook_signature(body, signature, secret)

def test_webhook_signature_rejects_modified_payload():
    body = b'{"event":"subscription.activated"}'
    secret = "unit-test-secret"
    signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert not verify_webhook_signature(body + b" ", signature, secret)

def test_subscription_checkout_signature_uses_payment_then_subscription():
    payment_id = "pay_test_123456"
    subscription_id = "sub_test_123456"
    secret = "unit-test-secret"
    digest = hmac.new(
        secret.encode(),
        f"{payment_id}|{subscription_id}".encode(),
        hashlib.sha256,
    ).hexdigest()
    assert verify_subscription_checkout_signature(payment_id, subscription_id, digest, secret)
    assert not verify_subscription_checkout_signature(subscription_id, payment_id, digest, secret)

def test_webhook_event_maps_to_access_state():
    assert status_for_event("subscription.activated") == "active"
    assert status_for_event("subscription.halted") == "past_due"
    assert status_for_event("subscription.cancelled") == "cancelled"
    assert status_for_event("subscription.updated", "completed") == "expired"

def test_period_end_uses_utc():
    value = period_end_from_epoch(1_700_000_000)
    assert value is not None
    assert value.tzinfo == timezone.utc
