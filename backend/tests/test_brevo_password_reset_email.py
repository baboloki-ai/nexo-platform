from unittest.mock import Mock, patch

from app import config
from app.services.password_reset_email import send_password_reset_email


def test_brevo_password_reset_email():
    with (
        patch.object(config, "BREVO_API_KEY", "test-api-key"),
        patch.object(config, "SMTP_FROM_EMAIL", "mothofelab@gmail.com"),
        patch.object(config, "FRONTEND_URL", "https://nuru.example.com"),
        patch("app.services.password_reset_email.httpx.post") as mock_post,
    ):
        mock_response = Mock()
        mock_post.return_value = mock_response

        send_password_reset_email(
            "customer@example.com",
            "test-reset-token",
        )

        mock_post.assert_called_once()
        mock_response.raise_for_status.assert_called_once()

        request = mock_post.call_args

        assert request.args[0] == "https://api.brevo.com/v3/smtp/email"
        assert request.kwargs["headers"]["api-key"] == "test-api-key"
        assert request.kwargs["json"]["to"][0]["email"] == "customer@example.com"
        assert "test-reset-token" in request.kwargs["json"]["textContent"]
