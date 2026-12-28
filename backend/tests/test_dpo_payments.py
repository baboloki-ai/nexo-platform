from decimal import Decimal
from datetime import datetime, timedelta
import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock, Event
from app.constants.payment import (
    PaymentFailureCode,
    PaymentMethod,
    PaymentProviderName,
    PaymentStatus,
    SettlementStatus,
)
from app.models.payment import Payment
from app.services.dpo_callback_service import DPOCallbackService
from app.services.dpo_reconciliation_service import DPOReconciliationService
from app.services.dpo_provider import (
    DPOAmbiguousOutcomeError,
    DPOProvider,
)
from app.services.payment_service import PaymentService
import app.services.payment_service as payment_service_module
import app.services.dpo_provider as dpo_provider_module
from app.services.notification_service import NotificationService
from tests.ride_flow import advance_to_accepted


FARE_P40 = {
    "pickup_location": "Main Mall",
    "pickup_latitude": -24.6545,
    "pickup_longitude": 25.9086,
    "destination": "Airport Junction",
    "destination_latitude": -24.6278,
    "destination_longitude": 25.9059,
    "proposed_fare": 40.0,
}


def _create_dpo_payment(
    passenger,
    driver,
    db_session: Session,
    token: str,
):
    selected = advance_to_accepted(
        passenger["client"],
        passenger["headers"],
        driver["client"],
        driver["headers"],
        driver["user"].id,
        payload={
            **FARE_P40,
            "payment_method": PaymentMethod.ONLINE_CARD,
        },
    )

    payment_id = selected["payment"]["id"]

    db_session.expire_all()
    payment = db_session.get(Payment, payment_id)

    assert payment is not None
    assert payment.method == PaymentMethod.ONLINE_CARD
    assert payment.provider == PaymentProviderName.DPO

    payment.provider_reference = token
    db_session.commit()
    db_session.refresh(payment)

    return payment


def _callback_payload(token: str) -> bytes:
    return (
        f"<API3G><TransactionToken>{token}</TransactionToken></API3G>"
    ).encode("utf-8")


def _mock_paid_verification(payment):
    return {
        "Result": "000",
        "FraudAlert": "000",
        "TransactionAmount": str(
            Decimal(str(payment.amount)).quantize(Decimal("0.01"))
        ),
        "TransactionCurrency": payment.currency,
    }
def test_dpo_push_endpoint_confirms_verified_payment(
    authenticated_passenger,
    authenticated_driver,
    db_session,
    monkeypatch,
):
    payment = _create_dpo_payment(
        authenticated_passenger,
        authenticated_driver,
        db_session,
        "DPO-PUSH-ENDPOINT-001",
    )

    monkeypatch.setattr(
        DPOProvider,
        "verify_token",
        staticmethod(lambda token: _mock_paid_verification(payment)),
    )

    monkeypatch.setattr(
        NotificationService,
        "queue_payment_updated",
        staticmethod(lambda **kwargs: None),
    )

    response = authenticated_passenger["client"].post(
        "/payments/dpo/push",
        content=_callback_payload("DPO-PUSH-ENDPOINT-001"),
        headers={"Content-Type": "application/xml"},
    )

    db_session.refresh(payment)

    assert response.status_code == 200
    assert "<Response>OK</Response>" in response.text
    assert payment.status == PaymentStatus.PAID


def test_dpo_push_endpoint_acknowledges_unconfirmed_payment(
    authenticated_passenger,
    authenticated_driver,
    db_session,
    monkeypatch,
):
    payment = _create_dpo_payment(
        authenticated_passenger,
        authenticated_driver,
        db_session,
        "DPO-PUSH-ENDPOINT-002",
    )

    monkeypatch.setattr(
        DPOProvider,
        "verify_token",
        staticmethod(lambda token: {"Result": "901"}),
    )

    response = authenticated_passenger["client"].post(
        "/payments/dpo/push",
        content=_callback_payload("DPO-PUSH-ENDPOINT-002"),
        headers={"Content-Type": "application/xml"},
    )

    db_session.refresh(payment)

    assert response.status_code == 200
    assert "<Response>OK</Response>" in response.text
    assert payment.status == PaymentStatus.PENDING
    assert payment.paid_at is None

def test_dpo_successful_payment_verification(
    authenticated_passenger,
    authenticated_driver,
    db_session: Session,
    monkeypatch,
):
    payment = _create_dpo_payment(
        authenticated_passenger,
        authenticated_driver,
        db_session,
        "DPO-SUCCESS-001",
    )

    monkeypatch.setattr(
        DPOProvider,
        "verify_token",
        staticmethod(
            lambda token: _mock_paid_verification(payment)
        ),
    )

    monkeypatch.setattr(
        NotificationService,
        "notify_payment_updated",
        staticmethod(lambda **kwargs: None),
    )

    result = DPOCallbackService.process_push(
        db_session,
        _callback_payload("DPO-SUCCESS-001"),
    )

    db_session.refresh(payment)

    assert result is True
    assert payment.status == PaymentStatus.PAID
    assert payment.paid_at is not None
    assert payment.settlement_status == SettlementStatus.NEXO_HELD


def test_dpo_failed_transaction_remains_unpaid(
    authenticated_passenger,
    authenticated_driver,
    db_session: Session,
    monkeypatch,
):
    payment = _create_dpo_payment(
        authenticated_passenger,
        authenticated_driver,
        db_session,
        "DPO-FAILED-001",
    )

    monkeypatch.setattr(
        DPOProvider,
        "verify_token",
        staticmethod(lambda token: {"Result": "901"}),
    )

    result = DPOCallbackService.process_push(
        db_session,
        _callback_payload("DPO-FAILED-001"),
    )

    db_session.refresh(payment)

    assert result is False
    assert payment.status == PaymentStatus.PENDING
    assert payment.paid_at is None

def test_dpo_fraud_alert_rejects_payment(
    authenticated_passenger,
    authenticated_driver,
    db_session: Session,
    monkeypatch,
):
    payment = _create_dpo_payment(
        authenticated_passenger,
        authenticated_driver,
        db_session,
        "DPO-FRAUD-001",
    )

    verification = _mock_paid_verification(payment)
    verification["FraudAlert"] = "002"

    monkeypatch.setattr(
        DPOProvider,
        "verify_token",
        staticmethod(lambda token: verification),
    )

    result = DPOCallbackService.process_push(
        db_session,
        _callback_payload("DPO-FRAUD-001"),
    )

    db_session.refresh(payment)

    assert result is False
    assert payment.status == PaymentStatus.FAILED
    assert payment.failure_code == PaymentFailureCode.FRAUD_ALERT
    assert payment.failed_at is not None
    assert "002" in payment.failure_message
def test_dpo_amount_mismatch_is_rejected(
    authenticated_passenger,
    authenticated_driver,
    db_session: Session,
    monkeypatch,
):
    payment = _create_dpo_payment(
        authenticated_passenger,
        authenticated_driver,
        db_session,
        "DPO-AMOUNT-001",
    )

    monkeypatch.setattr(
        DPOProvider,
        "verify_token",
        staticmethod(
            lambda token: {
                "Result": "000",
                "FraudAlert": "000",
                "TransactionAmount": "999.00",
                "TransactionCurrency": "BWP",
            }
        ),
    )

    with pytest.raises(HTTPException) as exc:
        DPOCallbackService.process_push(
            db_session,
            _callback_payload("DPO-AMOUNT-001"),
        )

    assert exc.value.status_code == 400

    db_session.refresh(payment)
    assert payment.status == PaymentStatus.PENDING


def test_dpo_currency_mismatch_is_rejected(
    authenticated_passenger,
    authenticated_driver,
    db_session: Session,
    monkeypatch,
):
    payment = _create_dpo_payment(
        authenticated_passenger,
        authenticated_driver,
        db_session,
        "DPO-CURRENCY-001",
    )

    monkeypatch.setattr(
        DPOProvider,
        "verify_token",
        staticmethod(
            lambda token: {
                "Result": "000",
                "FraudAlert": "000",
                "TransactionAmount": str(payment.amount),
                "TransactionCurrency": "USD",
            }
        ),
    )

    with pytest.raises(HTTPException) as exc:
        DPOCallbackService.process_push(
            db_session,
            _callback_payload("DPO-CURRENCY-001"),
        )

    assert exc.value.status_code == 400

    db_session.refresh(payment)
    assert payment.status == PaymentStatus.PENDING


def test_dpo_duplicate_callback_is_idempotent(
    authenticated_passenger,
    authenticated_driver,
    db_session: Session,
    monkeypatch,
):
    payment = _create_dpo_payment(
        authenticated_passenger,
        authenticated_driver,
        db_session,
        "DPO-DUPLICATE-001",
    )

    verification_calls = []

    def fake_verify(token):
        verification_calls.append(token)
        return _mock_paid_verification(payment)

    monkeypatch.setattr(
        DPOProvider,
        "verify_token",
        staticmethod(fake_verify),
    )

    monkeypatch.setattr(
        NotificationService,
        "notify_payment_updated",
        staticmethod(lambda **kwargs: None),
    )

    payload = _callback_payload("DPO-DUPLICATE-001")

    first_result = DPOCallbackService.process_push(
        db_session,
        payload,
    )

    second_result = DPOCallbackService.process_push(
        db_session,
        payload,
    )

    db_session.refresh(payment)

    assert first_result is True
    assert second_result is True
    assert payment.status == PaymentStatus.PAID
    assert len(verification_calls) == 1
def test_dpo_concurrent_callbacks_are_idempotent(
    authenticated_passenger,
    authenticated_driver,
    db_session: Session,
    test_session_factory,
    monkeypatch,
):
    payment = _create_dpo_payment(
        authenticated_passenger,
        authenticated_driver,
        db_session,
        "DPO-CONCURRENT-001",
    )

    payment_id = payment.id
    token = payment.provider_reference
    amount = str(Decimal(str(payment.amount)).quantize(Decimal("0.01")))
    currency = payment.currency

    verification_barrier = Barrier(2)
    verification_calls = []
    notifications = []
    notification_lock = Lock()

    def fake_verify(received_token):
        verification_calls.append(received_token)

        # Make both callbacks reach verification before either updates.
        verification_barrier.wait(timeout=15)

        return {
            "Result": "000",
            "FraudAlert": "000",
            "TransactionAmount": amount,
            "TransactionCurrency": currency,
        }

    def fake_notify(**kwargs):
        with notification_lock:
            notifications.append(kwargs)

    monkeypatch.setattr(
        DPOProvider,
        "verify_token",
        staticmethod(fake_verify),
    )

    monkeypatch.setattr(
        NotificationService,
        "queue_payment_updated",
        staticmethod(fake_notify),
    )

    payload = _callback_payload(token)

    def process_callback():
        with test_session_factory() as session:
            return DPOCallbackService.process_push(
                session,
                payload,
            )

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(process_callback),
            executor.submit(process_callback),
        ]

        results = [
            future.result(timeout=30)
            for future in futures
        ]

    with test_session_factory() as session:
        final_payment = session.get(Payment, payment_id)

        assert final_payment.status == PaymentStatus.PAID

    assert results == [True, True]
    assert len(verification_calls) == 2
    assert len(notifications) == 1

def test_dpo_unknown_transaction_token_returns_404(
    db_session: Session,
):
    with pytest.raises(HTTPException) as exc:
        DPOCallbackService.process_push(
            db_session,
            _callback_payload("UNKNOWN-DPO-TOKEN"),
        )

    assert exc.value.status_code == 404


def test_uncertain_dpo_checkout_cannot_be_retried(
    authenticated_passenger,
    authenticated_driver,
    db_session: Session,
    monkeypatch,
):
    payment = _create_dpo_payment(
        authenticated_passenger,
        authenticated_driver,
        db_session,
        "DPO-UNCERTAIN-001",
    )

    payment.provider_reference = None
    db_session.commit()

    monkeypatch.setattr(
        payment_service_module,
        "BACKEND_PUBLIC_URL",
        "https://api.example.test",
    )

    calls = []

    def uncertain_checkout(**kwargs):
        calls.append(kwargs)
        raise DPOAmbiguousOutcomeError()

    monkeypatch.setattr(
        DPOProvider,
        "create_checkout",
        staticmethod(uncertain_checkout),
    )

    with pytest.raises(DPOAmbiguousOutcomeError):
        PaymentService.create_dpo_checkout(
            db_session,
            payment.id,
            authenticated_passenger["user"],
        )
    assert calls[0]["redirect_url"] == (
        "https://api.example.test/payments/dpo/return"
    )
    assert calls[0]["back_url"] == (
        "https://api.example.test/payments/dpo/push"
    )
    db_session.refresh(payment)

    assert payment.status == PaymentStatus.PROCESSING
    assert payment.provider_reference is None

    with pytest.raises(HTTPException) as exc:
        PaymentService.create_dpo_checkout(
            db_session,
            payment.id,
            authenticated_passenger["user"],
        )

    assert exc.value.status_code == 409
    assert len(calls) == 1

def test_dpo_verify_company_reference(monkeypatch):
    monkeypatch.setattr(
        dpo_provider_module,
        "DPO_COMPANY_TOKEN",
        "TEST-COMPANY-TOKEN",
    )

    captured = []

    def fake_send_request(root):
        captured.append(root)
        return {"Result": "900"}

    monkeypatch.setattr(
        DPOProvider,
        "_send_request",
        staticmethod(fake_send_request),
    )

    for verify_transaction, expected in [
        (False, "0"),
        (True, "1"),
    ]:
        result = DPOProvider.verify_company_reference(
            "RYDE-123-1",
            verify_transaction=verify_transaction,
        )

        root = captured[-1]

        assert result["Result"] == "900"
        assert root.findtext("Request") == "verifyToken"
        assert root.findtext("CompanyToken") == "TEST-COMPANY-TOKEN"
        assert root.findtext("CompanyRef") == "RYDE-123-1"
        assert root.findtext("VerifyTransaction") == expected
        assert root.find("TransactionToken") is None

    assert len(captured) == 2
def _prepare_processing_payment(
    passenger,
    driver,
    db_session,
    token,
):
    payment = _create_dpo_payment(
        passenger,
        driver,
        db_session,
        token,
    )

    payment.status = PaymentStatus.PROCESSING
    db_session.commit()
    db_session.refresh(payment)

    return payment


def test_dpo_reconciliation_rejects_lost_claim(
    authenticated_passenger,
    authenticated_driver,
    db_session,
    monkeypatch,
):
    payment = _prepare_processing_payment(
        authenticated_passenger,
        authenticated_driver,
        db_session,
        "DPO-CLAIM-LOST-001",
    )

    payment.reconciliation_claim_token = "current-claim-token"
    payment.reconciliation_claimed_until = (
        datetime.utcnow() + timedelta(minutes=5)
    )
    db_session.commit()

    def unexpected_verification(*args, **kwargs):
        pytest.fail("DPO verification must not run with a lost claim")

    monkeypatch.setattr(
        DPOProvider,
        "verify_company_reference",
        staticmethod(unexpected_verification),
    )

    result = DPOReconciliationService.reconcile_payment(
        db_session,
        payment.id,
        claim_token="old-claim-token",
    )

    db_session.refresh(payment)

    assert result["status"] == "claim_lost"
    assert payment.status == PaymentStatus.PROCESSING
    assert payment.reconciliation_claim_token == "current-claim-token"
def test_dpo_reconciliation_claim_is_exclusive_between_workers(
    authenticated_passenger,
    authenticated_driver,
    db_session,
    test_session_factory,
    monkeypatch,
):
    payment = _prepare_processing_payment(
        authenticated_passenger,
        authenticated_driver,
        db_session,
        "DPO-CLAIM-CONCURRENCY-001",
    )

    first_worker_claimed = Event()
    release_first_worker = Event()

    claim_tokens = []
    claim_lock = Lock()

    def paused_reconcile(db, payment_id, claim_token=None):
        with claim_lock:
            claim_tokens.append(claim_token)
            invocation = len(claim_tokens)

        if invocation == 1:
            first_worker_claimed.set()

            if not release_first_worker.wait(timeout=10):
                raise TimeoutError("First worker was not released.")

        return {
            "status": "test_claimed",
            "payment_id": payment_id,
        }

    monkeypatch.setattr(
        DPOReconciliationService,
        "reconcile_payment",
        staticmethod(paused_reconcile),
    )

    def run_worker():
        session = test_session_factory()

        try:
            return DPOReconciliationService.reconcile_due_payments(
                session,
                limit=1,
            )
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        first_worker = executor.submit(run_worker)

        assert first_worker_claimed.wait(timeout=10), (
            "First worker did not acquire its claim."
        )

        second_worker = executor.submit(run_worker)
        second_result = second_worker.result(timeout=10)

        release_first_worker.set()
        first_result = first_worker.result(timeout=10)

    assert first_result["processed"] == 1
    assert second_result["processed"] == 0

    assert len(claim_tokens) == 1
    assert claim_tokens[0] is not None

    db_session.expire_all()

    stored_payment = (
        db_session.query(Payment)
        .filter(Payment.id == payment.id)
        .one()
    )

    assert stored_payment.reconciliation_claim_token is None
    assert stored_payment.reconciliation_claimed_until is None

def test_dpo_reconciliation_rejects_fraud_alert(
    authenticated_passenger,
    authenticated_driver,
    db_session,
    monkeypatch,
):
    payment = _prepare_processing_payment(
        authenticated_passenger,
        authenticated_driver,
        db_session,
        "DPO-RECONCILE-FRAUD-001",
    )

    verification = _mock_paid_verification(payment)
    verification["FraudAlert"] = "002"

    monkeypatch.setattr(
        DPOProvider,
        "verify_company_reference",
        staticmethod(
            lambda company_reference, verify_transaction=False: verification
        ),
    )

    result = DPOReconciliationService.reconcile_payment(
        db_session,
        payment.id,
    )

    db_session.refresh(payment)

    assert result["status"] == "fraud_alert_rejected"
    assert payment.status == PaymentStatus.FAILED
    assert payment.failure_code == PaymentFailureCode.FRAUD_ALERT
    assert payment.failed_at is not None
    assert payment.reconciliation_next_attempt_at is None
    assert "002" in payment.failure_message
def test_dpo_fraud_alert_rejects_payment_only_with_current_claim(
    authenticated_passenger,
    authenticated_driver,
    db_session,
    test_session_factory,
    monkeypatch,
):
    payment = _prepare_processing_payment(
        authenticated_passenger,
        authenticated_driver,
        db_session,
        "DPO-FRAUD-CLAIM-001",
    )

    old_claim_token = "old-worker-claim-token"
    new_claim_token = "new-worker-claim-token"

    payment.reconciliation_claim_token = old_claim_token
    payment.reconciliation_claimed_until = (
        datetime.utcnow() + timedelta(minutes=5)
    )
    db_session.commit()

    verification = _mock_paid_verification(payment)
    verification["FraudAlert"] = "002"

    def replace_claim(company_reference, verify_transaction=False):
        other_session = test_session_factory()

        try:
            other_payment = (
                other_session.query(Payment)
                .filter(Payment.id == payment.id)
                .one()
            )

            other_payment.reconciliation_claim_token = new_claim_token
            other_payment.reconciliation_claimed_until = (
                datetime.utcnow() + timedelta(minutes=5)
            )
            other_session.commit()
        finally:
            other_session.close()

        return verification

    monkeypatch.setattr(
        DPOProvider,
        "verify_company_reference",
        staticmethod(replace_claim),
    )

    result = DPOReconciliationService.reconcile_payment(
        db_session,
        payment.id,
        claim_token=old_claim_token,
    )

    db_session.refresh(payment)

    assert result["status"] == "claim_lost"
    assert payment.status == PaymentStatus.PROCESSING
    assert payment.reconciliation_claim_token == new_claim_token
@pytest.mark.parametrize(
    "mismatch_type",
    [
        "missing_amount",
        "invalid_amount",
        "wrong_amount",
        "wrong_currency",
    ],
)
def test_dpo_reconciliation_rejects_amount_or_currency_mismatch(
    authenticated_passenger,
    authenticated_driver,
    db_session,
    monkeypatch,
    mismatch_type,
):
    payment = _prepare_processing_payment(
        authenticated_passenger,
        authenticated_driver,
        db_session,
        f"DPO-RECONCILE-MISMATCH-{mismatch_type}",
    )

    verification = _mock_paid_verification(payment)

    if mismatch_type == "missing_amount":
        verification.pop("TransactionAmount")
    elif mismatch_type == "invalid_amount":
        verification["TransactionAmount"] = "not-a-number"
    elif mismatch_type == "wrong_amount":
        verification["TransactionAmount"] = "999.99"
    elif mismatch_type == "wrong_currency":
        verification["TransactionCurrency"] = "USD"

    monkeypatch.setattr(
        DPOProvider,
        "verify_company_reference",
        staticmethod(
            lambda company_reference, verify_transaction=False: verification
        ),
    )

    result = DPOReconciliationService.reconcile_payment(
        db_session,
        payment.id,
    )

    db_session.refresh(payment)

    assert result["status"] == "amount_or_currency_mismatch"
    assert payment.status == PaymentStatus.FAILED
    assert payment.failure_code == PaymentFailureCode.AMOUNT_MISMATCH
    assert payment.failed_at is not None
    assert payment.reconciliation_next_attempt_at is None
    assert payment.reconciliation_last_error is not None
def test_dpo_reconciliation_successful_final_acknowledgement(
    authenticated_passenger,
    authenticated_driver,
    db_session,
    monkeypatch,
):
    payment = _prepare_processing_payment(
        authenticated_passenger,
        authenticated_driver,
        db_session,
        "DPO-RECONCILE-001",
    )

    calls = []

    def fake_verify(company_reference, verify_transaction=False):
        calls.append(verify_transaction)

        if not verify_transaction:
            return _mock_paid_verification(payment)

        return {"Result": "000"}

    monkeypatch.setattr(
        DPOProvider,
        "verify_company_reference",
        staticmethod(fake_verify),
    )

    monkeypatch.setattr(
        NotificationService,
        "notify_payment_updated",
        staticmethod(lambda **kwargs: None),
    )

    result = DPOReconciliationService.reconcile_payment(
        db_session,
        payment.id,
    )

    db_session.refresh(payment)

    assert result["status"] == "verified"
    assert payment.status == PaymentStatus.PAID
    assert payment.provider_verified_at is not None
    assert calls == [False, True]


def test_dpo_failed_final_acknowledgement_keeps_payment_paid(
    authenticated_passenger,
    authenticated_driver,
    db_session,
    monkeypatch,
):
    payment = _prepare_processing_payment(
        authenticated_passenger,
        authenticated_driver,
        db_session,
        "DPO-RECONCILE-002",
    )

    def fake_verify(company_reference, verify_transaction=False):
        if not verify_transaction:
            return _mock_paid_verification(payment)

        raise DPOAmbiguousOutcomeError()

    monkeypatch.setattr(
        DPOProvider,
        "verify_company_reference",
        staticmethod(fake_verify),
    )

    monkeypatch.setattr(
        NotificationService,
        "notify_payment_updated",
        staticmethod(lambda **kwargs: None),
    )

    result = DPOReconciliationService.reconcile_payment(
        db_session,
        payment.id,
    )

    db_session.refresh(payment)

    assert result["status"] == "acknowledgement_pending"
    assert payment.status == PaymentStatus.PAID
    assert payment.provider_verified_at is None

def test_dpo_final_acknowledgement_can_be_retried(
    authenticated_passenger,
    authenticated_driver,
    db_session,
    monkeypatch,
):
    payment = _prepare_processing_payment(
        authenticated_passenger,
        authenticated_driver,
        db_session,
        "DPO-RECONCILE-003",
    )

    calls = []
    notification_calls = []

    def fake_verify(company_reference, verify_transaction=False):
        calls.append(verify_transaction)

        if not verify_transaction:
            return _mock_paid_verification(payment)

        if calls.count(True) == 1:
            raise DPOAmbiguousOutcomeError()

        return {"Result": "000"}

    monkeypatch.setattr(
        DPOProvider,
        "verify_company_reference",
        staticmethod(fake_verify),
    )

    monkeypatch.setattr(
        NotificationService,
        "queue_payment_updated",
        staticmethod(
            lambda **kwargs: notification_calls.append(kwargs)
        ),
    )

    first_result = DPOReconciliationService.reconcile_payment(
        db_session,
        payment.id,
    )

    db_session.refresh(payment)

    assert first_result["status"] == "acknowledgement_pending"
    assert payment.status == PaymentStatus.PAID
    assert payment.provider_verified_at is None
    # Simulate the retry cooldown having expired.
    payment.reconciliation_next_attempt_at = (
        datetime.utcnow() - timedelta(seconds=1)
    )
    db_session.commit()

    second_result = DPOReconciliationService.reconcile_payment(
        db_session,
        payment.id,
    )

    db_session.refresh(payment)

    assert second_result["status"] == "verified"
    assert payment.status == PaymentStatus.PAID
    assert payment.provider_verified_at is not None

    # Initial verification once; final acknowledgement twice.
    assert calls == [False, True, True]

    # Payment notification is not repeated during acknowledgement retry.
    assert len(notification_calls) == 1

@pytest.mark.parametrize(
    "fraud_alert, expected",
    [
        ("000", True),
        ("001", True),
        ("003", True),
        ("005", True),
        ("002", False),
        ("004", False),
        ("006", False),
        (None, False),
        ("999", False),
    ],
)
def test_dpo_fraud_alert_code_validation(fraud_alert, expected):
    verification = {}

    if fraud_alert is not None:
        verification["FraudAlert"] = fraud_alert

    assert (
        DPOProvider.is_fraud_alert_acceptable(verification)
        is expected
    )