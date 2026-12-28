import logging
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from uuid import uuid4


from sqlalchemy import or_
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


logger = logging.getLogger(__name__)


class DPOReconciliationService:

    MAX_RECONCILIATION_ATTEMPTS = 8
    RECONCILIATION_CLAIM_MINUTES = 5

    RETRY_DELAYS_MINUTES = (
        1,
        2,
        5,
        15,
        30,
        60,
        120,
    )
    @staticmethod
    def _owns_reconciliation_claim(
        payment: Payment,
        claim_token: str | None,
    ) -> bool:
        if claim_token is None:
            return True

        return (
            payment.reconciliation_claim_token == claim_token
            and payment.reconciliation_claimed_until is not None
            and payment.reconciliation_claimed_until > datetime.utcnow()
           )

    @staticmethod
    def _schedule_retry(
        db: Session,
        payment_id: int,
        error: str,
        claim_token: str | None = None,
    ) -> dict:

        payment = (
            db.query(Payment)
            .filter(Payment.id == payment_id)
            .with_for_update()
            .populate_existing()
            .first()
        )

        if payment is None:
            return {
                "status": "not_found",
                "payment_id": payment_id,
            }
        if not DPOReconciliationService._owns_reconciliation_claim(
            payment,
            claim_token,
        ):
            db.rollback()
            return {
                "status": "claim_lost",
                "payment_id": payment_id,
            }
        if not DPOReconciliationService._owns_reconciliation_claim(
            payment,
            claim_token,
        ):
            db.rollback()
            return {
                "status": "claim_lost",
                "payment_id": payment_id,
            }
        if not DPOReconciliationService._owns_reconciliation_claim(
            payment,
            claim_token,
        ):
            db.rollback()
            return {
                "status": "claim_lost",
                "payment_id": payment_id,
            }
        if payment.provider_verified_at is not None:
            return {
                "status": "already_verified",
                "payment_id": payment_id,
            }

        attempts = payment.reconciliation_attempts + 1

        payment.reconciliation_attempts = attempts
        payment.reconciliation_last_error = error[:1000]
        payment.updated_at = datetime.utcnow()

        if attempts >= DPOReconciliationService.MAX_RECONCILIATION_ATTEMPTS:

            payment.reconciliation_next_attempt_at = None

            status = "retries_exhausted"

        else:

            delay = (
                DPOReconciliationService.RETRY_DELAYS_MINUTES[
                    attempts - 1
                ]
            )

            payment.reconciliation_next_attempt_at = (
                datetime.utcnow() + timedelta(minutes=delay)
            )

            status = "retry_scheduled"

        db.commit()

        return {
            "status": status,
            "payment_id": payment_id,
            "attempts": attempts,
            "next_attempt_at": payment.reconciliation_next_attempt_at,
        }

    @staticmethod
    def _retry_not_due(payment: Payment) -> dict | None:

        now = datetime.utcnow()

        if (
            payment.reconciliation_attempts
            >= DPOReconciliationService.MAX_RECONCILIATION_ATTEMPTS
            and payment.reconciliation_next_attempt_at is None
        ):
            return {
                "status": "retries_exhausted",
                "payment_id": payment.id,
                "attempts": payment.reconciliation_attempts,
            }

        next_attempt = payment.reconciliation_next_attempt_at

        if next_attempt is not None and next_attempt > now:
            return {
                "status": "retry_not_due",
                "payment_id": payment.id,
                "next_attempt_at": next_attempt,
            }

        return None

    @staticmethod
    def _acknowledge_payment(
        db: Session,
        payment_id: int,
        claim_token: str | None = None,
    ) -> dict:

        payment = (
            db.query(Payment)
            .filter(Payment.id == payment_id)
            .first()
        )

        if payment is None:
            return {
                "status": "not_found",
                "payment_id": payment_id,
            }
        if not DPOReconciliationService._owns_reconciliation_claim(
            payment,
            claim_token,
        ):
            db.rollback()
            return {
                "status": "claim_lost",
                "payment_id": payment_id,
            }
        if payment.status != PaymentStatus.PAID:
            return {
                "status": "not_paid",
                "payment_id": payment_id,
            }

        if payment.provider_verified_at is not None:
            return {
                "status": "already_verified",
                "payment_id": payment_id,
            }

        retry_result = (
            DPOReconciliationService._retry_not_due(payment)
        )

        if retry_result is not None:
            return retry_result

        company_reference = (
            f"RYDE-{payment.id}-{payment.attempt_number}"
        )

        try:

            acknowledgement = (
                DPOProvider.verify_company_reference(
                    company_reference,
                    verify_transaction=True,
                )
            )

        except Exception as exc:

            db.rollback()

            logger.exception(
                "DPO final acknowledgement failed for payment %s",
                payment_id,
            )

            retry_result = DPOReconciliationService._schedule_retry(
                db,
                payment_id,
                f"Final acknowledgement error: {exc}",
                claim_token=claim_token,
            )

            if retry_result["status"] == "retry_scheduled":
                retry_result["status"] = "acknowledgement_pending"

            return retry_result

        if acknowledgement.get("Result") != "000":

            retry_result = DPOReconciliationService._schedule_retry(
                db,
                payment_id,
                (
                    "Final acknowledgement returned: "
                    f"{acknowledgement.get('Result')}"
                ),
                claim_token=claim_token,
            )

            if retry_result["status"] == "retry_scheduled":
                retry_result["status"] = "acknowledgement_pending"

            return retry_result

        payment = (
            db.query(Payment)
            .filter(Payment.id == payment_id)
            .with_for_update()
            .first()
        )

        if (
            payment is None
            or payment.status != PaymentStatus.PAID
            or not DPOReconciliationService._owns_reconciliation_claim(
                payment,
                claim_token,
            )
        ):

            db.rollback()

            return {
                "status": "payment_changed",
                "payment_id": payment_id,
            }

        if payment.provider_verified_at is None:

            now = datetime.utcnow()

            payment.provider_verified_at = now
            payment.reconciliation_next_attempt_at = None
            payment.reconciliation_last_error = None
            payment.updated_at = now

            db.commit()

        return {
            "status": "verified",
            "payment_id": payment_id,
        }

    @staticmethod
    def reconcile_due_payments(
        db: Session,
        limit: int = 50,
    ) -> dict:
        """Process DPO card payments using atomic database claims."""

        results = []

        while len(results) < limit:
            now = datetime.utcnow()

            payment = (
                db.query(Payment)
                .filter(
                    Payment.provider == PaymentProviderName.DPO,
                    Payment.method == PaymentMethod.ONLINE_CARD,
                    Payment.status.in_([
                        PaymentStatus.PROCESSING,
                        PaymentStatus.PAID,
                    ]),
                    Payment.provider_verified_at.is_(None),
                    Payment.reconciliation_attempts
                    < DPOReconciliationService.MAX_RECONCILIATION_ATTEMPTS,
                    or_(
                        Payment.reconciliation_next_attempt_at.is_(None),
                        Payment.reconciliation_next_attempt_at <= now,
                    ),
                    or_(
                        Payment.reconciliation_claim_token.is_(None),
                        Payment.reconciliation_claimed_until.is_(None),
                        Payment.reconciliation_claimed_until <= now,
                    ),
                )
                .order_by(Payment.id.asc())
                .populate_existing()
                .with_for_update(skip_locked=True)
                .first()
            )

            if payment is None:
                break

            payment_id = payment.id
            claim_token = str(uuid4())

            payment.reconciliation_claim_token = claim_token
            payment.reconciliation_claimed_until = (
                now + timedelta(
                    minutes=DPOReconciliationService.RECONCILIATION_CLAIM_MINUTES
                )
            )

            db.commit()

            try:
                result = DPOReconciliationService.reconcile_payment(
                    db,
                    payment_id,
                    claim_token=claim_token,
                )
                results.append(result)

            except Exception:
                db.rollback()
                logger.exception(
                    "Unexpected DPO reconciliation error for payment %s",
                    payment_id,
                )
                results.append({
                    "status": "error",
                    "payment_id": payment_id,
                })

            finally:
                try:
                    db.query(Payment).filter(
                        Payment.id == payment_id,
                        Payment.reconciliation_claim_token == claim_token,
                    ).update(
                        {
                            Payment.reconciliation_claim_token: None,
                            Payment.reconciliation_claimed_until: None,
                        },
                        synchronize_session=False,
                    )
                    db.commit()

                except Exception:
                    db.rollback()
                    logger.exception(
                        "Failed to release DPO reconciliation claim for payment %s",
                        payment_id,
                    )

        return {
            "processed": len(results),
            "results": results,
        }
    @staticmethod
    def reconcile_payment(
        db: Session,
        payment_id: int,
        claim_token: str | None = None,
    ) -> dict:

        payment = (
            db.query(Payment)
            .filter(Payment.id == payment_id)
            .with_for_update()
            .populate_existing()
            .first()
        )

        if payment is None:
            return {
                "status": "not_found",
                "payment_id": payment_id,
            }
        if not DPOReconciliationService._owns_reconciliation_claim(
            payment,
            claim_token,
        ):
            db.rollback()
            return {
                "status": "claim_lost",
                "payment_id": payment_id,
            }
        if (
            payment.provider != PaymentProviderName.DPO
            or payment.method != PaymentMethod.ONLINE_CARD
        ):
            return {
                "status": "not_applicable",
                "payment_id": payment_id,
            }

        if payment.status == PaymentStatus.PAID:

            if payment.provider_verified_at is not None:
                return {
                    "status": "already_verified",
                    "payment_id": payment_id,
                }

            retry_result = (
                DPOReconciliationService._retry_not_due(payment)
            )

            if retry_result is not None:
                return retry_result

            db.commit()

            return DPOReconciliationService._acknowledge_payment(
                db,
                payment_id,
                claim_token=claim_token,
            )

        if payment.status != PaymentStatus.PROCESSING:

            return {
                "status": "not_processing",
                "payment_id": payment_id,
                "payment_status": payment.status,
            }

        retry_result = (
            DPOReconciliationService._retry_not_due(payment)
        )

        if retry_result is not None:
            return retry_result

        company_reference = (
            f"RYDE-{payment.id}-{payment.attempt_number}"
        )

        expected_amount = Decimal(
            str(payment.amount)
        ).quantize(Decimal("0.01"))

        expected_currency = payment.currency

        db.commit()

        try:

            verified = DPOProvider.verify_company_reference(
                company_reference,
                verify_transaction=False,
            )

        except Exception as exc:

            db.rollback()

            logger.exception(
                "DPO initial verification failed for payment %s",
                payment_id,
            )

            return DPOReconciliationService._schedule_retry(
                db,
                payment_id,
                f"Initial verification error: {exc}",
                claim_token=claim_token,
            )

        result_code = verified.get("Result")

        if result_code != "000":

            return DPOReconciliationService._schedule_retry(
                db,
                payment_id,
                f"DPO transaction not yet confirmed: {result_code}",
                claim_token=claim_token,
            )
        if not DPOProvider.is_fraud_alert_acceptable(verified):
            fraud_alert = verified.get("FraudAlert", "missing")

            payment = (
                db.query(Payment)
                .filter(Payment.id == payment_id)
                .with_for_update()
                .populate_existing()
                .first()
            )

            if payment is None or payment.status != PaymentStatus.PROCESSING:
                db.rollback()
                return {
                    "status": "payment_changed_during_reconciliation",
                    "payment_id": payment_id,
                }

            if not DPOReconciliationService._owns_reconciliation_claim(
                payment,
                claim_token,
            ):
                db.rollback()
                return {
                    "status": "claim_lost",
                    "payment_id": payment_id,
                }

            now = datetime.utcnow()
            payment.status = PaymentStatus.FAILED
            payment.failed_at = now
            payment.failure_code = PaymentFailureCode.FRAUD_ALERT
            payment.failure_message = f"DPO fraud alert: {fraud_alert}"
            payment.reconciliation_next_attempt_at = None
            payment.reconciliation_last_error = f"DPO fraud alert: {fraud_alert}"
            payment.updated_at = now

            db.commit()

            logger.warning(
                "DPO fraud alert rejected payment %s: %s",
                payment_id,
                fraud_alert,
            )

            return {
                "status": "fraud_alert_rejected",
                "payment_id": payment_id,
            }
        try:
            verified_amount = Decimal(
                str(verified["TransactionAmount"])
            ).quantize(Decimal("0.01"))
        except (KeyError, InvalidOperation, TypeError, ValueError):
            verified_amount = None

        verified_currency = verified.get("TransactionCurrency")

        if (
            verified_amount is None
            or verified_amount != expected_amount
            or verified_currency != expected_currency
        ):
            payment = (
                db.query(Payment)
                .filter(Payment.id == payment_id)
                .with_for_update()
                .populate_existing()
                .first()
            )

            if payment is None or payment.status != PaymentStatus.PROCESSING:
                db.rollback()
                return {
                    "status": "payment_changed_during_reconciliation",
                    "payment_id": payment_id,
                }

            if not DPOReconciliationService._owns_reconciliation_claim(
                payment,
                claim_token,
            ):
                db.rollback()
                return {
                    "status": "claim_lost",
                    "payment_id": payment_id,
                }

            now = datetime.utcnow()
            payment.status = PaymentStatus.FAILED
            payment.failed_at = now
            payment.failure_code = PaymentFailureCode.AMOUNT_MISMATCH
            payment.failure_message = "DPO transaction amount or currency mismatch"
            payment.reconciliation_next_attempt_at = None
            payment.reconciliation_last_error = payment.failure_message
            payment.updated_at = now

            db.commit()

            logger.warning(
                "DPO amount or currency mismatch for payment %s",
                payment_id,
            )

            return {
                "status": "amount_or_currency_mismatch",
                "payment_id": payment_id,
            }

        payment = (
            db.query(Payment)
            .filter(Payment.id == payment_id)
            .with_for_update()
            .first()
        )

        if (
            payment is None
            or payment.status != PaymentStatus.PROCESSING
            or not DPOReconciliationService._owns_reconciliation_claim(
                payment,
                claim_token,
            )
        ):
            db.rollback()

            return {
                "status": "payment_changed_during_reconciliation",
                "payment_id": payment_id,
            }

        now = datetime.utcnow()

        payment.status = PaymentStatus.PAID
        payment.paid_at = now
        payment.settlement_status = SettlementStatus.NEXO_HELD
        payment.reconciliation_next_attempt_at = None
        payment.reconciliation_last_error = None
        payment.updated_at = now

        ride = (
            db.query(RideRequest)
            .filter(RideRequest.id == payment.ride_id)
            .first()
        )

        if ride is not None:
            NotificationService.queue_payment_updated(
                db=db,
                passenger_id=ride.passenger_id,
                driver_id=ride.accepted_driver_id,
                ride_id=ride.id,
                payment_id=payment.id,
                status=payment.status,
            )

        db.commit()
        db.refresh(payment)

        return DPOReconciliationService._acknowledge_payment(
            db,
            payment_id,
            claim_token=claim_token,
        )
