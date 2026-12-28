import asyncio
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import (
    INTERNAL_VERIFY_SECRET,
    RIDE_OFFER_EXPIRY_SWEEP_INTERVAL_SECONDS,
    DPO_RECONCILIATION_SWEEP_INTERVAL_SECONDS,
    DPO_COMPANY_TOKEN,
)
from app.database.database import SessionLocal
import app.models  # noqa: F401  — register all models on Base.metadata
from app.routers import admin
from app.routers import driver
from app.routers import driver_push
from app.routers import passenger_push
from app.routers import internal
from app.routers import passenger
from app.routers import payment
from app.routers import notification
from app.routers import ride_request
from app.routers import trip
from app.routers import user
from app.routers import vehicle

from app.services.notification_service import NotificationService
from app.services.notification_worker import notification_delivery_loop
from app.services.ride_offer_expiry_service import RideOfferExpiryService
from app.services.dpo_reconciliation_service import DPOReconciliationService

from app.websocket.routes import router as websocket_router


# ==========================================================
# Background: RideOffer TTL expiry sweep
# ==========================================================

async def _ride_offer_expiry_loop(stop_event: asyncio.Event) -> None:
    """
    Periodically expire stale pending RideOffers without blocking startup.
    Uses a dedicated DB session per sweep; stops cleanly on shutdown.
    """
    interval = RIDE_OFFER_EXPIRY_SWEEP_INTERVAL_SECONDS
    while not stop_event.is_set():
        try:
            db = SessionLocal()
            try:
                expired = await asyncio.to_thread(
                    RideOfferExpiryService.expire_stale_offers,
                    db,
                )
                if expired:
                    print(f"⏰ Expired {expired} stale RideOffer(s).")
            finally:
                db.close()
        except Exception as exc:
            print(f"⚠️ RideOffer expiry sweep failed: {exc}")

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except asyncio.TimeoutError:
            pass


# ==========================================================

# ==========================================================
# Background: DPO payment reconciliation
# ==========================================================

async def _dpo_reconciliation_loop(stop_event: asyncio.Event) -> None:
    """Periodically reconcile due DPO card payments."""
    interval = DPO_RECONCILIATION_SWEEP_INTERVAL_SECONDS

    while not stop_event.is_set():
        try:
            db = SessionLocal()
            try:
                result = await asyncio.to_thread(
                    DPOReconciliationService.reconcile_due_payments,
                    db,
                )
                processed = result.get("processed", 0)
                if processed:
                    print(
                        f"DPO reconciliation processed {processed} payment(s)."
                    )
            finally:
                db.close()
        except Exception as exc:
            print(f"DPO reconciliation sweep failed: {exc}")

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except asyncio.TimeoutError:
            pass


# Application Lifespan
# ==========================================================

@asynccontextmanager
async def lifespan(app: FastAPI):

    print("\n========================================")
    print("🚖 NEXO Backend Starting...")
    print("========================================")

    NotificationService.bind_event_loop(
        asyncio.get_running_loop()
    )

    print("✅ NotificationService initialized.")

    if INTERNAL_VERIFY_SECRET:
        print("✅ Internal verification endpoint enabled.")
    else:
        print(
            "⚠ NEXO_INTERNAL_VERIFY_SECRET is unset. "
            "Internal driver/vehicle verification and wallet credit are disabled. "
            "Production ops must configure this secret."
        )

    stop_event = asyncio.Event()

    notification_task = asyncio.create_task(
        notification_delivery_loop(stop_event),
        name="notification-delivery-loop",
    )
    print("Persistent notification worker started.")

    expiry_task = None
    disable_sweep = os.getenv(
        "NEXO_DISABLE_RIDE_OFFER_EXPIRY_SWEEP", ""
    ).lower() in ("1", "true", "yes")

    if not disable_sweep:
        expiry_task = asyncio.create_task(
            _ride_offer_expiry_loop(stop_event),
            name="ride-offer-expiry-loop",
        )
        print("✅ RideOffer expiry sweep started.")
    else:
        print("⏭ RideOffer expiry sweep disabled.")

    dpo_task = None
    disable_dpo_sweep = os.getenv(
        "NEXO_DISABLE_DPO_RECONCILIATION_SWEEP", ""
    ).lower() in ("1", "true", "yes")

    if disable_dpo_sweep:
        print("DPO reconciliation sweep disabled by configuration.")
    elif not DPO_COMPANY_TOKEN:
        print(
            "DPO reconciliation sweep not started: "
            "DPO_COMPANY_TOKEN is not configured."
        )
    else:
        dpo_task = asyncio.create_task(
            _dpo_reconciliation_loop(stop_event),
            name="dpo-reconciliation-loop",
        )
        print("DPO reconciliation sweep started.")

    yield

    print("\n========================================")
    print("🛑 NEXO Backend Shutting Down...")
    print("========================================")

    stop_event.set()
    notification_task.cancel()
    try:
        await notification_task
    except asyncio.CancelledError:
        pass

    print("Persistent notification worker stopped.")
    if expiry_task is not None:
        expiry_task.cancel()
        try:
            await expiry_task
        except asyncio.CancelledError:
            pass
        print("✅ RideOffer expiry sweep stopped.")

    if dpo_task is not None:
        dpo_task.cancel()
        try:
            await dpo_task
        except asyncio.CancelledError:
            pass
        print("DPO reconciliation sweep stopped.")


app = FastAPI(
    title="NEXO Ride API",
    version="3.0.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://fearless-cooperation-production-3702.up.railway.app",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==========================================================
# Routers
# ==========================================================

app.include_router(user.router)
app.include_router(driver.router)
app.include_router(driver_push.router)
app.include_router(passenger_push.router)
app.include_router(passenger.router)
app.include_router(vehicle.router)
app.include_router(ride_request.router)
app.include_router(trip.router)
app.include_router(payment.router)
app.include_router(notification.router)
app.include_router(internal.router)
# WebSocket Routes
app.include_router(websocket_router)
app.include_router(admin.router)
# ==========================================================
# Home
# ==========================================================

@app.get("/")
def home():
    return {
        "company": "NEXO Technologies",
        "product": "NEXO Ride",
        "message": "The Future of Mobility"
    }


# ==========================================================
# Health Check
# ==========================================================

@app.get("/health")
def health():
    return {
        "status": "OK"
    }