from secrets import token_urlsafe
from unittest.mock import MagicMock

import pytest

from app.core.config import settings
from app.services import mail


@pytest.mark.parametrize("purpose", ["verify_email", "set_password", "reset"])
def test_message(purpose, monkeypatch, caplog):
    monkeypatch.setattr(settings, "smtp_from", "sender@example.com")
    smtp = MagicMock()
    monkeypatch.setattr(mail.smtplib, "SMTP", smtp)
    token = token_urlsafe()
    mail.send("recipient@example.com", purpose, token)
    server = smtp.return_value.__enter__.return_value
    server.starttls.assert_called_once()
    content = server.send_message.call_args.args[0].get_content()
    assert token in content
    if purpose != "reset":
        assert "/" + purpose.replace("_", "-") + "#token=" + token in content
    smtp.side_effect = OSError(token)
    mail.send("recipient@example.com", purpose, token)
    assert token not in caplog.text
