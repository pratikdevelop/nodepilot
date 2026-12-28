from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from .database import engine, SessionLocal
from .auth import router as auth_router
from .billing import router as billing_router, seed_plan_catalog
from .nodes import router as nodes_router
from .config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Schema changes are applied through versioned Supabase migrations rather
    # than DDL at every application startup.
    async with SessionLocal() as db:
        schema_exists = await db.scalar(text("SELECT to_regclass('nodepilot.users')"))
        if schema_exists is None:
            raise RuntimeError(
                "NodePilot database schema is missing. Apply the committed Supabase migration first."
            )
        await seed_plan_catalog(db)

    try:
        yield
    finally:
        await engine.dispose()


app = FastAPI(title="NodePilot API", version="0.4.0", lifespan=lifespan)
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
    """Readiness check used by Render; include the Supabase database dependency."""
    try:
        async with SessionLocal() as db:
            await db.execute(text("SELECT 1"))
            schema_exists = await db.scalar(text("SELECT to_regclass('nodepilot.users')"))
            if schema_exists is None:
                raise RuntimeError("NodePilot database schema is missing")
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ok", "service": "nodepilot-api", "version": "0.4.0"}
