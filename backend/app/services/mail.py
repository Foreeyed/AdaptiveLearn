import logging
import smtplib
import ssl
from email.message import EmailMessage

from fastapi import HTTPException

from app.core.config import settings


def check_mail():
    if (
        not settings.smtp_host
        or not settings.smtp_from
        or (
            settings.app_env == "production"
            and not settings.public_origin.startswith("https://")
        )
    ):
        raise HTTPException(503)


def send(address: str, purpose: str, value: str):
    try:
        msg = EmailMessage()
        msg["From"] = settings.smtp_from
        msg["To"] = address
        msg["Subject"] = (
            "AdaptiveLearn · "
            + {
                "verify_email": "Подтвердите адрес",
                "set_password": "Установите пароль",
                "reset": "Восстановление пароля",
            }[purpose]
        )
        if purpose == "reset":
            msg.set_content(f"Код восстановления — {value}. Действует 10 минут.")
        else:
            path = purpose.replace("_", "-")
            msg.set_content(
                f"Откройте ссылку в течение 24 часов.\n{settings.public_origin.rstrip('/')}/{path}#token={value}"
            )
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if settings.smtp_user:
                smtp.login(
                    settings.smtp_user, settings.smtp_password.get_secret_value()
                )
            smtp.send_message(msg)
    except (OSError, smtplib.SMTPException, ValueError, RuntimeError):
        logging.getLogger(__name__).error("Mail delivery failed for %s", purpose)
