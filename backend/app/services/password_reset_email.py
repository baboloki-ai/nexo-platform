import httpx

from app import config


def send_password_reset_email(
    recipient_email: str,
    reset_token: str,
) -> None:
    if not config.BREVO_API_KEY or not config.SMTP_FROM_EMAIL:
        raise RuntimeError("Password reset email service is not configured.")

    reset_url = f"{config.FRONTEND_URL}/reset-password?token={reset_token}"

    payload = {
        "sender": {
            "email": config.SMTP_FROM_EMAIL,
            "name": "NURU",
        },
        "to": [
            {"email": recipient_email}
        ],
        "subject": "NEXO Ride - Reset Your Password",
        "textContent": f"""Hello,

We received a request to reset your NEXO Ride password.

Use the link below to create a new password:

{reset_url}

This link expires in 30 minutes and can only be used once.

If you did not request a password reset, you can safely ignore this email.

NEXO Ride
""",
    }

    response = httpx.post(
        "https://api.brevo.com/v3/smtp/email",
        headers={
            "api-key": config.BREVO_API_KEY,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        json=payload,
        timeout=20.0,
    )

    response.raise_for_status()