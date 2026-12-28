import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from .database import get_db
from .models import Node, Membership, Subscription, Plan, SubscriptionStatus, NodeSnapshot
from .schemas import NodeIn
from .auth import current_user
from .security import encrypt_secret, decrypt_secret
from .rpc import NodeRpcError, collect_node_status
from .config import settings

router = APIRouter(prefix="/api/v1/nodes", tags=["nodes"])

async def get_org_id(user, db):
    return await db.scalar(
        select(Membership.organization_id).where(Membership.user_id == user.id)
    )

async def get_owned_node(node_id: str, org_id, db: AsyncSession) -> Node:
    try:
        parsed_id = uuid.UUID(node_id)
    except ValueError as exc:
        raise HTTPException(400, "Invalid node ID") from exc
    node = await db.scalar(
        select(Node).where(Node.id == parsed_id, Node.organization_id == org_id)
    )
    if not node:
        raise HTTPException(404, "Node not found")
    return node

def snapshot_payload(snapshot):
    if not snapshot:
        return None
    return {
        "block_height": snapshot.block_height,
        "headers": snapshot.headers,
        "peer_count": snapshot.peer_count,
        "chain": snapshot.chain,
        "captured_at": snapshot.captured_at.isoformat() if snapshot.captured_at else None,
    }

def health_for(snapshot) -> str:
    if not snapshot or not snapshot.captured_at:
        return "not_checked"
    captured = snapshot.captured_at
    if captured.tzinfo is None:
        captured = captured.replace(tzinfo=timezone.utc)
    max_age = max(180, settings.node_poll_interval_seconds * 3)
    if datetime.now(timezone.utc) - captured > timedelta(seconds=max_age):
        return "stale"
    return "healthy"

@router.get("")
async def list_nodes(user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    org_id = await get_org_id(user, db)
    if not org_id:
        raise HTTPException(404, "Organization not found")
    latest_snapshot_id = (
        select(NodeSnapshot.id)
        .where(NodeSnapshot.node_id == Node.id)
        .order_by(NodeSnapshot.captured_at.desc())
        .limit(1)
        .correlate(Node)
        .scalar_subquery()
    )
    rows = (
        await db.execute(
            select(Node, NodeSnapshot)
            .outerjoin(NodeSnapshot, NodeSnapshot.id == latest_snapshot_id)
            .where(Node.organization_id == org_id)
            .order_by(Node.created_at.desc())
        )
    ).all()

    result = []
    for node, snapshot in rows:
        result.append({
            "id": str(node.id),
            "name": node.name,
            "rpc_url": node.rpc_url,
            "created_at": node.created_at.isoformat() if node.created_at else None,
            "health": health_for(snapshot),
            "latest_snapshot": snapshot_payload(snapshot),
        })
    return result

@router.post("", status_code=201)
async def add_node(body: NodeIn, user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    org_id = await get_org_id(user, db)
    if not org_id:
        raise HTTPException(404, "Organization not found")

    sub = await db.scalar(
        select(Subscription).where(Subscription.organization_id == org_id)
    )
    subscription_active = bool(sub and sub.status == SubscriptionStatus.active)
    provider_allowed = bool(sub and sub.provider == "razorpay")
    mock_allowed = bool(
        sub
        and sub.provider == "mock"
        and settings.mock_billing_enabled
        and sub.current_period_end is not None
        and sub.current_period_end > datetime.now(timezone.utc)
    )
    if not subscription_active or not (provider_allowed or mock_allowed):
        raise HTTPException(402, "An active subscription is required")

    plan = await db.get(Plan, sub.plan_id)
    count = await db.scalar(
        select(func.count()).select_from(Node).where(Node.organization_id == org_id)
    )
    if not plan or count >= plan.node_limit:
        raise HTTPException(403, "Your plan node limit has been reached")

    # Test the HTTPS endpoint and credentials before saving the encrypted secret.
    try:
        metrics = await collect_node_status(
            str(body.rpc_url), body.rpc_username, body.rpc_password
        )
    except NodeRpcError as exc:
        raise HTTPException(422, str(exc)) from exc

    node = Node(
        organization_id=org_id,
        name=body.name,
        rpc_url=str(body.rpc_url),
        rpc_username=body.rpc_username,
        encrypted_rpc_password=encrypt_secret(body.rpc_password),
    )
    db.add(node)
    await db.flush()
    snapshot = NodeSnapshot(
        node_id=node.id,
        block_height=metrics["block_height"],
        headers=metrics["headers"],
        peer_count=metrics["peer_count"],
        chain=metrics["chain"],
    )
    db.add(snapshot)
    await db.commit()
    return {
        "id": str(node.id),
        "name": node.name,
        "health": "healthy",
        "latest_snapshot": snapshot_payload(snapshot),
    }

@router.post("/{node_id}/check")
async def check_node(node_id: str, user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    org_id = await get_org_id(user, db)
    node = await get_owned_node(node_id, org_id, db)
    try:
        password = decrypt_secret(node.encrypted_rpc_password)
        metrics = await collect_node_status(node.rpc_url, node.rpc_username, password)
    except NodeRpcError as exc:
        raise HTTPException(502, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, "Unable to read the stored RPC credentials.") from exc

    snapshot = NodeSnapshot(
        node_id=node.id,
        block_height=metrics["block_height"],
        headers=metrics["headers"],
        peer_count=metrics["peer_count"],
        chain=metrics["chain"],
    )
    db.add(snapshot)
    await db.commit()
    return {
        "health": "healthy",
        "metrics": metrics,
        "captured_at": snapshot.captured_at.isoformat() if snapshot.captured_at else None,
    }

@router.get("/{node_id}/metrics")
async def node_metrics(
    node_id: str,
    hours: int = Query(default=24, ge=1, le=168),
    user=Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    org_id = await get_org_id(user, db)
    node = await get_owned_node(node_id, org_id, db)
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    snapshots = (
        await db.scalars(
            select(NodeSnapshot)
            .where(
                NodeSnapshot.node_id == node.id,
                NodeSnapshot.captured_at >= cutoff,
            )
            .order_by(NodeSnapshot.captured_at.asc())
        )
    ).all()
    return {
        "node_id": str(node.id),
        "hours": hours,
        "samples": [snapshot_payload(item) for item in snapshots],
    }

@router.delete("/{node_id}", status_code=204)
async def delete_node(node_id: str, user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    org_id = await get_org_id(user, db)
    node = await get_owned_node(node_id, org_id, db)
    await db.delete(node)
    await db.commit()
