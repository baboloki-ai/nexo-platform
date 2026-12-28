from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session
from xml.sax.saxutils import escape
from app.config import FRONTEND_PUBLIC_URL
from app.database.dependencies import get_db
from app.models.payment import Payment
from app.models.user import User
from app.schemas.payment import (
    PaymentCheckoutResponse,
    PaymentPublic,
)
from app.services.dpo_callback_service import DPOCallbackService
from app.services.payment_service import PaymentService
from app.utils.dependencies import get_current_user

router = APIRouter(
    prefix="/payments",
    tags=["Payments"],
)


@router.post(
    "/{payment_id}/checkout",
    response_model=PaymentCheckoutResponse,
)
def create_checkout(
    payment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return PaymentService.create_dpo_checkout(
        db,
        payment_id,
        current_user,
    )


@router.post(
    "/dpo/push",
    response_class=Response,
)
async def dpo_push(
    request: Request,
    db: Session = Depends(get_db),
):
    payload = await request.body()

    DPOCallbackService.process_push(db, payload)

    return Response(
        content="<API3G><Response>OK</Response></API3G>",
        media_type="application/xml",
        status_code=200,
    )

@router.get("/dpo/return")
def dpo_return(
    request: Request,
    db: Session = Depends(get_db),
):
    token = (
        request.query_params.get("TransactionToken")
        or request.query_params.get("ID")
    )

    if not token:
        return {
            "status": "unknown",
            "message": "Missing DPO transaction reference.",
        }

    payment = (
        db.query(Payment)
        .filter(
            Payment.provider == "dpo",
            Payment.provider_reference == token,
        )
        .first()
    )

    payload = (
        f"<API3G><TransactionToken>{escape(token)}</TransactionToken></API3G>"
    ).encode("utf-8")

    # This performs DPO's server-to-server verification. The browser redirect
    # itself is never treated as proof that the payment succeeded.
    paid = DPOCallbackService.process_push(db, payload)

    if FRONTEND_PUBLIC_URL and payment is not None:
        return RedirectResponse(
            url=f"{FRONTEND_PUBLIC_URL}/passenger/ride/{payment.ride_id}",
            status_code=303,
        )

    return {
        "status": "paid" if paid else "pending",
        "message": (
            "Payment verified successfully."
            if paid
            else "Payment is not yet confirmed. Please refresh shortly."
        ),
    }
@router.post(
    "/{payment_id}/confirm-cash",
    response_model=PaymentPublic,
)
def confirm_cash(
    payment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return PaymentService.confirm_cash(
        db,
        payment_id,
        current_user,
    )