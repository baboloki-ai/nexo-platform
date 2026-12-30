import os
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation

from dotenv import load_dotenv

load_dotenv()


def _env_decimal(name: str, default: str) -> Decimal:
    raw = (os.getenv(name) or default).strip()
    try:
        value = Decimal(raw)
    except (InvalidOperation, ValueError):
        value = Decimal(default)
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


DATABASE_URL = os.getenv("DATABASE_URL")
SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM = os.getenv("ALGORITHM")
ACCESS_TOKEN_EXPIRE_MINUTES = int(
    os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES")
)
RIDE_OFFER_TTL_SECONDS = int(os.getenv("RIDE_OFFER_TTL_SECONDS", "300"))
WEB_PUSH_TIMEOUT_SECONDS = float(
    os.getenv("WEB_PUSH_TIMEOUT_SECONDS", "10")
)
WEBSOCKET_SEND_TIMEOUT_SECONDS = float(
    os.getenv("WEBSOCKET_SEND_TIMEOUT_SECONDS", "10")
)
RIDE_OFFER_EXPIRY_SWEEP_INTERVAL_SECONDS = int(
    os.getenv("RIDE_OFFER_EXPIRY_SWEEP_INTERVAL_SECONDS", "30")
)

INTERNAL_VERIFY_SECRET = (
    os.getenv("NEXO_INTERNAL_VERIFY_SECRET", "").strip() or None
)

NEXO_FARE_PER_KM = _env_decimal("NEXO_FARE_PER_KM", "2.50")
VAPID_PUBLIC_KEY = (os.getenv("VAPID_PUBLIC_KEY") or "").strip() or None
VAPID_PRIVATE_KEY = (os.getenv("VAPID_PRIVATE_KEY") or "").strip() or None
VAPID_CLAIM_EMAIL = (
    os.getenv("VAPID_CLAIM_EMAIL") or "mailto:nexo@localhost"
).strip()

# Password-reset email delivery.
BREVO_API_KEY = (os.getenv("BREVO_API_KEY") or "").strip() or None
SMTP_HOST = (os.getenv("SMTP_HOST") or "").strip() or None
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USERNAME = (os.getenv("SMTP_USERNAME") or "").strip() or None
SMTP_PASSWORD = (os.getenv("SMTP_PASSWORD") or "").strip() or None
SMTP_FROM_EMAIL = (os.getenv("SMTP_FROM_EMAIL") or "").strip() or None
SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "true").strip().lower() == "true"
FRONTEND_URL = (
    os.getenv("FRONTEND_URL") or "http://localhost:5173"
).strip().rstrip("/")
# DPO Pay by Network configuration
DPO_COMPANY_TOKEN = (
    os.getenv("DPO_COMPANY_TOKEN") or ""
).strip() or None

DPO_API_URL = (
    os.getenv("DPO_API_URL")
    or "https://secure.3gdirectpay.com/API/v6/"
).strip()

DPO_CHECKOUT_URL = (
    os.getenv("DPO_CHECKOUT_URL")
    or "https://secure.3gdirectpay.com//payv2.php"
).strip()

DPO_SERVICE_TYPE_NAME = (
    os.getenv("DPO_SERVICE_TYPE_NAME") or ""
).strip() or None

BACKEND_PUBLIC_URL = (
    os.getenv("BACKEND_PUBLIC_URL") or ""
).strip().rstrip("/") or None
print("ALGORITHM:", ALGORITHM)
print("ACCESS_TOKEN_EXPIRE_MINUTES:", ACCESS_TOKEN_EXPIRE_MINUTES)
print("RIDE_OFFER_TTL_SECONDS:", RIDE_OFFER_TTL_SECONDS)

DPO_RECONCILIATION_SWEEP_INTERVAL_SECONDS = int(os.getenv('DPO_RECONCILIATION_SWEEP_INTERVAL_SECONDS', '60'))

# Public frontend origin used after hosted payment checkout returns.
FRONTEND_PUBLIC_URL = (
    os.getenv("FRONTEND_PUBLIC_URL") or ""
).strip().rstrip("/") or None
