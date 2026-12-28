from datetime import datetime
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree as ET

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.constants.payment import (
    PaymentFailureCode,
    PaymentMethod,
    PaymentProviderName,
    PaymentStatus,
    SettlementStatus,
)
from app.models.payment import Payment
from app.models.ride_request import RideRequest
from app.services.dpo_provider import DPOProvider
from app.services.notification_service import NotificationService


class DPOCallbackService:

    @staticmethod
    def _parse_xml(payload: bytes) -> dict:
        try:
            root = ET.fromstring(payload)
        except ET.ParseError:
            raise HTTPException(
                status_code=400,
                detail="Invalid DPO notification XML.",
            )

        return {
            child.tag.split("}")[-1]: (child.text or "").strip()
            for child in root
        }

    @staticmethod
    def process_push(db: Session, payload: bytes) -> bool:
        notification = DPOCallbackService._parse_xml(payload)

        token = notification.get("TransactionToken")

        if not token:
            raise HTTPException(
                status_code=400,
                detail="Missing DPO transaction token.",
            )

        payment = (
            db.query(Payment)
            .filter(
                Payment.provider == PaymentProviderName.DPO,
                Payment.provider_reference == token,
                Payment.method == PaymentMethod.ONLINE_CARD,
            )
            .first()
        )

        if payment is None:
            raise HTTPException(
                status_code=404,
                detail="Payment not found.",
            )

        if payment.status == PaymentStatus.PAID:
            return True

        # Never trust the notification alone.
        # Independently verify the transaction with DPO.
        verified = DPOProvider.verify_token(token)

        if verified.get("Result") != "000":
            return False
        if not DPOProvider.is_fraud_alert_acceptable(verified):
            now = datetime.utcnow()
            fraud_alert = verified.get("FraudAlert", "missing")

            result = (
                db.query(Payment)
                .filter(
                    Payment.id == payment.id,
                    Payment.status.in_(PaymentStatus.OPEN),
                )
                .update(
                    {
                        Payment.status: PaymentStatus.FAILED,
                        Payment.failed_at: now,
                        Payment.failure_code: PaymentFailureCode.FRAUD_ALERT,
                        Payment.failure_message: f"DPO fraud alert: {fraud_alert}",
                        Payment.reconciliation_next_attempt_at: None,
                        Payment.updated_at: now,
                    },
                    synchronize_session=False,
                )
            )

            db.commit()
            db.refresh(payment)

            if result == 0:
                return payment.status == PaymentStatus.PAID

            return False
        try:
            verified_amount = Decimal(
                str(verified["TransactionAmount"])
            ).quantize(Decimal("0.01"))

            expected_amount = Decimal(
                str(payment.amount)
            ).quantize(Decimal("0.01"))

        except (KeyError, InvalidOperation):
            raise HTTPException(
                status_code=502,
                detail="DPO returned an invalid payment amount.",
            )

        verified_currency = verified.get("TransactionCurrency")

        if (
            verified_amount != expected_amount
            or verified_currency != payment.currency
        ):
            raise HTTPException(
                status_code=400,
                detail="DPO payment amount or currency mismatch.",
            )

        now = datetime.utcnow()

        result = (
            db.query(Payment)
            .filter(
                Payment.id == payment.id,
                Payment.provider == PaymentProviderName.DPO,
                Payment.provider_reference == token,
                Payment.method == PaymentMethod.ONLINE_CARD,
                Payment.status.in_(PaymentStatus.OPEN),
            )
            .update(
                {
                    Payment.status: PaymentStatus.PAID,
                    Payment.paid_at: now,
                    Payment.settlement_status: SettlementStatus.NEXO_HELD,
                    Payment.updated_at: now,
                },
                synchronize_session=False,
            )
        )

        # Do not create duplicate notifications for an already
        # processed payment.
        if result == 0:
            db.rollback()
            db.refresh(payment)
            return payment.status == PaymentStatus.PAID

        # Load the ride before committing the payment transaction.
        ride = (
            db.query(RideRequest)
            .filter(RideRequest.id == payment.ride_id)
            .first()
        )

        # Queue notifications inside the same transaction as payment.
        if ride is not None:
            NotificationService.queue_payment_updated(
                db=db,
                passenger_id=ride.passenger_id,
                driver_id=ride.accepted_driver_id,
                ride_id=ride.id,
                payment_id=payment.id,
                status=PaymentStatus.PAID,
            )

        # Payment and notification records commit together.
        db.commit()

        db.refresh(payment)

        return True