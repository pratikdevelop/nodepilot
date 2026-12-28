from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from .database import get_db
from .models import Node, Membership, Subscription, Plan, SubscriptionStatus
from .schemas import NodeIn
from .auth import current_user
from .security import encrypt_secret

router = APIRouter(prefix="/api/v1/nodes", tags=["nodes"])

async def get_org_id(user, db):
    return await db.scalar(select(Membership.organization_id).where(Membership.user_id == user.id))

@router.get("")
async def list_nodes(user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    org_id = await get_org_id(user, db)
    if not org_id: raise HTTPException(404, "Organization not found")
    rows = (await db.scalars(select(Node).where(Node.organization_id == org_id).order_by(Node.created_at.desc()))).all()
    return [{"id": str(n.id), "name": n.name, "rpc_url": n.rpc_url, "created_at": n.created_at} for n in rows]

@router.post("", status_code=201)
async def add_node(body: NodeIn, user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    org_id = await get_org_id(user, db)
    sub = await db.scalar(select(Subscription).where(Subscription.organization_id == org_id))
    if not sub or sub.status != SubscriptionStatus.active:
        raise HTTPException(402, "An active paid subscription is required")
    plan = await db.get(Plan, sub.plan_id)
    count = await db.scalar(select(func.count()).select_from(Node).where(Node.organization_id == org_id))
    if not plan or count >= plan.node_limit:
        raise HTTPException(403, "Your plan node limit has been reached")
    node = Node(organization_id=org_id, name=body.name, rpc_url=str(body.rpc_url), rpc_username=body.rpc_username, encrypted_rpc_password=encrypt_secret(body.rpc_password))
    db.add(node)
    await db.commit()
    return {"id": str(node.id), "name": node.name}

@router.delete("/{node_id}", status_code=204)
async def delete_node(node_id: str, user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    import uuid
    org_id = await get_org_id(user, db)
    node = await db.scalar(select(Node).where(Node.id == uuid.UUID(node_id), Node.organization_id == org_id))
    if not node: raise HTTPException(404, "Node not found")
    await db.delete(node)
    await db.commit()
