import asyncio
import logging
from datetime import datetime, timedelta, timezone
from sqlalchemy import delete, select

from .database import SessionLocal
from .models import Node, NodeSnapshot
from .rpc import NodeRpcError, collect_node_status
from .security import decrypt_secret
from .config import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("nodepilot.worker")

async def poll_once() -> int:
    """Poll all configured nodes once and persist successful read-only snapshots."""
    async with SessionLocal() as db:
        nodes = (await db.scalars(select(Node).order_by(Node.created_at.asc()))).all()
        successful = 0
        for node in nodes:
            try:
                password = decrypt_secret(node.encrypted_rpc_password)
                metrics = await collect_node_status(
                    node.rpc_url, node.rpc_username, password
                )
                db.add(NodeSnapshot(
                    node_id=node.id,
                    block_height=metrics["block_height"],
                    headers=metrics["headers"],
                    peer_count=metrics["peer_count"],
                    chain=metrics["chain"],
                ))
                await db.commit()
                successful += 1
            except (NodeRpcError, ValueError) as exc:
                await db.rollback()
                logger.warning("node_check_failed node_id=%s reason=%s", node.id, str(exc))
            except Exception:
                await db.rollback()
                logger.exception("node_check_unexpected_error node_id=%s", node.id)
        retention_days = max(1, settings.node_snapshot_retention_days)
        cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
        result = await db.execute(
            delete(NodeSnapshot).where(NodeSnapshot.captured_at < cutoff)
        )
        deleted = result.rowcount or 0
        await db.commit()
        if deleted:
            logger.info(
                "snapshot_retention_complete deleted=%s retention_days=%s",
                deleted,
                retention_days,
            )
        return successful

async def main() -> None:
    interval = max(30, settings.node_poll_interval_seconds)
    logger.info("NodePilot polling worker started interval_seconds=%s", interval)
    while True:
        try:
            count = await poll_once()
            logger.info("poll_cycle_complete successful_nodes=%s", count)
        except Exception:
            logger.exception("poll_cycle_failed")
        await asyncio.sleep(interval)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("NodePilot polling worker stopped")
