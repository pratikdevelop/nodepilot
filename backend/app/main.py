from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from .database import engine, Base, SessionLocal
from .auth import router as auth_router
from .billing import router as billing_router, seed_plan_catalog
from .nodes import router as nodes_router
from .config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as db:
        await seed_plan_catalog(db)
    yield
    await engine.dispose()


app = FastAPI(title="NodePilot API", version="0.3.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in settings.frontend_origin.split(",")
        if origin.strip()
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "X-Razorpay-Signature",
        "X-Razorpay-Event-Id",
    ],
)
app.include_router(auth_router)
app.include_router(billing_router)
app.include_router(nodes_router)


@app.get("/health")
async def health():
    """Readiness check used by Render; include the database dependency."""
    try:
        async with SessionLocal() as db:
            await db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ok", "service": "nodepilot-api", "version": "0.3.0"}
