"""
FastAPI application entry point cho hệ thống ngân hàng phân tán Hub-Spoke.

Kiến trúc:
  - 1 Hub MySQL  : metadata + FEDERATED UNION views (all_customers, all_accounts, …)
  - 3 Spoke MySQL: HN (Spoke 1), DN (Spoke 2), HCM (Spoke 3) – lưu dữ liệu gốc

Khởi động:
  uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
"""

import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from db import get_hub_connection, get_spoke_connection, get_pool

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


async def _periodic_2pc_recovery(interval_seconds: int = 30) -> None:
    from app.routers.transactions import recover_pending_cross_branch_transfers

    while True:
        try:
            recovery = await asyncio.to_thread(recover_pending_cross_branch_transfers)
            if recovery["checked"]:
                logger.info("2PC periodic recovery result: %s", recovery)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("2PC periodic recovery failed: %s", exc)
        await asyncio.sleep(interval_seconds)


# ── Lifespan: khởi tạo connection pools khi startup ──────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Khởi tạo tất cả connection pools trước khi nhận request."""
    logger.info("Initialising database connection pools …")
    errors = []

    # Hub
    try:
        get_pool(db_type="hub")
        logger.info("✓ Hub pool ready")
    except Exception as exc:
        logger.warning("✗ Hub pool failed: %s", exc)
        errors.append(("hub", str(exc)))

    # Spokes
    for region in ("HN", "DN", "HCM"):
        try:
            get_pool(db_type="spoke", region=region)
            logger.info("✓ Spoke %s pool ready", region)
        except Exception as exc:
            logger.warning("✗ Spoke %s pool failed: %s", region, exc)
            errors.append((region, str(exc)))

    if errors:
        logger.warning("Some pools failed to initialise: %s", errors)
    else:
        logger.info("All connection pools initialised successfully.")

    try:
        from app.routers.transactions import recover_pending_cross_branch_transfers

        recovery = recover_pending_cross_branch_transfers()
        if recovery["checked"]:
            logger.info("2PC startup recovery result: %s", recovery)
    except Exception as exc:
        logger.warning("2PC startup recovery skipped/failed: %s", exc)

    recovery_task = asyncio.create_task(_periodic_2pc_recovery())

    yield  # Application runs here

    recovery_task.cancel()
    with suppress(asyncio.CancelledError):
        await recovery_task

    logger.info("Application shutdown.")


# ── FastAPI app ───────────────────────────────────────────────────────────────

app = FastAPI(
    title="Distributed Banking API",
    description=(
        "RESTful API cho hệ thống ngân hàng phân tán Hub-Spoke.\n\n"
        "**Kiến trúc**: 1 Hub + 3 Spoke (HN, DN, HCM).\n\n"
        "**2PC**: Cross-branch transfer dùng XA Transaction."
    ),
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Register routers ──────────────────────────────────────────────────────────

from app.routers import customers, accounts, transactions, staff, reports  # noqa: E402

app.include_router(customers.router)
app.include_router(accounts.router)
app.include_router(transactions.router)
app.include_router(staff.router)
app.include_router(reports.router)


# ── Health check ──────────────────────────────────────────────────────────────

@app.get("/health", tags=["system"], summary="Kiểm tra kết nối tất cả database")
def health_check():
    """
    Kiểm tra kết nối đến Hub và 3 Spoke.
    Trả về status của từng node: ok | error.
    """
    results = {}

    # Hub
    try:
        conn = get_hub_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT 1")
        cursor.fetchone()
        cursor.close()
        conn.close()
        results["hub"] = "ok"
    except Exception as exc:
        results["hub"] = f"error: {exc}"

    # Spokes
    for region in ("HN", "DN", "HCM"):
        try:
            conn = get_spoke_connection(region)
            cursor = conn.cursor()
            cursor.execute("SELECT 1")
            cursor.fetchone()
            cursor.close()
            conn.close()
            results[f"spoke_{region}"] = "ok"
        except Exception as exc:
            results[f"spoke_{region}"] = f"error: {exc}"

    overall = "ok" if all(v == "ok" for v in results.values()) else "degraded"
    return {"status": overall, "nodes": results}


# ── Root ──────────────────────────────────────────────────────────────────────

@app.get("/", tags=["system"], summary="API info")
def root():
    """Thông tin cơ bản về API."""
    return {
        "name": "Distributed Banking API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health",
    }
