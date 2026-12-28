from decimal import Decimal
from urllib.parse import urlencode
from xml.etree import ElementTree as ET

import httpx
from fastapi import HTTPException

from app.config import (
    DPO_API_URL,
    DPO_CHECKOUT_URL,
    DPO_COMPANY_TOKEN,
    DPO_SERVICE_TYPE_NAME,
)
from app.models.payment import Payment
from app.models.ride_request import RideRequest

class DPOAmbiguousOutcomeError(HTTPException):
    def __init__(self):
        super().__init__(
            status_code=502,
            detail=(
                "DPO transaction outcome is uncertain. "
                "Do not create another checkout. "
                "Payment reconciliation is required."
            ),
        )
class DPOProvider:

    TIMEOUT = 25.0
    SAFE_FRAUD_ALERT_CODES = {"000", "001", "003", "005"}

    @staticmethod
    def is_fraud_alert_acceptable(verification: dict) -> bool:
        fraud_alert = verification.get("FraudAlert")

        return fraud_alert in DPOProvider.SAFE_FRAUD_ALERT_CODES
    @staticmethod
    def _add(parent, name, value):
        element = ET.SubElement(parent, name)
        element.text = str(value)
        return element

    @staticmethod
    def _send_request(root):
        if not DPO_COMPANY_TOKEN:
            raise HTTPException(
                status_code=503,
                detail="DPO payment gateway is not configured.",
            )

        payload = ET.tostring(
            root,
            encoding="utf-8",
            xml_declaration=True,
        )

        try:
            response = httpx.post(
                DPO_API_URL,
                content=payload,
                headers={
                    "Content-Type": "application/xml; charset=utf-8",
                    "Accept": "application/xml",
                },
                timeout=DPOProvider.TIMEOUT,
            )

        except (
            httpx.ConnectTimeout,
            httpx.ConnectError,
            httpx.PoolTimeout,
        ) as exc:
            raise HTTPException(
                status_code=503,
                detail="Could not establish a connection to DPO.",
            ) from exc

        except httpx.RequestError as exc:
            raise DPOAmbiguousOutcomeError() from exc

        try:
            response.raise_for_status()

        except httpx.HTTPStatusError as exc:
            if 400 <= response.status_code < 500:
                raise HTTPException(
                    status_code=502,
                    detail="DPO rejected the payment request.",
                ) from exc

            raise DPOAmbiguousOutcomeError() from exc

        try:
            result = ET.fromstring(response.content)

        except ET.ParseError as exc:
            raise DPOAmbiguousOutcomeError() from exc

        return {
            child.tag.split("}")[-1]: (child.text or "").strip()
            for child in result
        }
    @staticmethod
    def create_checkout(
        payment: Payment,
        ride: RideRequest,
        redirect_url: str,
        back_url: str,
    ) -> dict:

        if not DPO_COMPANY_TOKEN:
            raise HTTPException(
                status_code=503,
                detail="DPO credentials are not configured.",
            )

        if not DPO_SERVICE_TYPE_NAME:
            raise HTTPException(
                status_code=503,
                detail="DPO service type is not configured.",
            )

        if ride.passenger is None:
            raise HTTPException(
                status_code=400,
                detail="Passenger information is unavailable.",
            )

        passenger = ride.passenger

        amount = Decimal(payment.amount).quantize(
            Decimal("0.01")
        )

        company_ref = (
            f"RYDE-{payment.id}-{payment.attempt_number}"
        )

        root = ET.Element("API3G")

        DPOProvider._add(
            root,
            "CompanyToken",
            DPO_COMPANY_TOKEN,
        )

        DPOProvider._add(
            root,
            "Request",
            "createToken",
        )

        transaction = ET.SubElement(root, "Transaction")

        fields = {
            "PaymentAmount": f"{amount:.2f}",
            "PaymentCurrency": payment.currency,
            "CompanyRef": company_ref,
            "CompanyRefUnique": "1",
            "RedirectURL": redirect_url,
            "BackURL": back_url,
            "PTL": "1",
            "DefaultPayment": "CC",
            "customerFirstName": passenger.first_name,
            "customerLastName": passenger.last_name,
            "TransactionSource": "Mobile",
        }

        if passenger.email:
            fields["customerEmail"] = passenger.email

        for name, value in fields.items():
            DPOProvider._add(
                transaction,
                name,
                value,
            )

        services = ET.SubElement(root, "Services")
        service = ET.SubElement(services, "Service")

        DPOProvider._add(
            service,
            "ServiceTypeName",
            DPO_SERVICE_TYPE_NAME,
        )

        DPOProvider._add(
            service,
            "ServiceDescription",
            f"RyDEAppeal ride {ride.id}",
        )

        service_date = (
            ride.requested_at.strftime("%Y/%m/%d %H:%M")
            if ride.requested_at
            else ""
        )

        if not service_date:
            raise HTTPException(
                status_code=400,
                detail="Ride service date is unavailable.",
            )

        DPOProvider._add(
            service,
            "ServiceDate",
            service_date,
        )

        result = DPOProvider._send_request(root)

        if result.get("Result") != "000":
            raise HTTPException(
                status_code=502,
                detail="DPO could not create the payment session.",
            )

        transaction_token = result.get("TransToken")

        if not transaction_token:
            raise DPOAmbiguousOutcomeError()

        checkout_url = (
            f"{DPO_CHECKOUT_URL}?"
            f"{urlencode({'ID': transaction_token})}"
        )

        return {
            "transaction_token": transaction_token,
            "company_reference": company_ref,
            "checkout_url": checkout_url,
        }

    @staticmethod
    def verify_token(transaction_token: str) -> dict:

        root = ET.Element("API3G")

        DPOProvider._add(
            root,
            "CompanyToken",
            DPO_COMPANY_TOKEN or "",
        )

        DPOProvider._add(
            root,
            "Request",
            "verifyToken",
        )

        DPOProvider._add(
            root,
            "TransactionToken",
            transaction_token,
        )

        result = DPOProvider._send_request(root)

        return result
    @staticmethod
    def verify_company_reference(
        company_reference: str,
        verify_transaction: bool = False,
    ) -> dict:

        if not DPO_COMPANY_TOKEN:
            raise HTTPException(
                status_code=503,
                detail="DPO payment gateway is not configured.",
            )

        root = ET.Element("API3G")

        DPOProvider._add(
            root,
            "CompanyToken",
            DPO_COMPANY_TOKEN,
        )

        DPOProvider._add(
            root,
            "Request",
            "verifyToken",
        )

        DPOProvider._add(
            root,
            "CompanyRef",
            company_reference,
        )

        DPOProvider._add(
            root,
            "VerifyTransaction",
            "1" if verify_transaction else "0",
        )

        return DPOProvider._send_request(root)