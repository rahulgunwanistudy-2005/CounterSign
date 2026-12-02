"""Receipt email. Without a provider key, mail is skipped and the skip is logged."""

import logging
from dataclasses import dataclass
from typing import Protocol

import httpx

from packages.settings import Settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Email:
    to: str
    subject: str
    text: str
    idempotency_key: str


class Mailer(Protocol):
    async def send(self, email: Email) -> bool: ...


class NoMailer:
    async def send(self, email: Email) -> bool:
        logger.info("email skipped, no provider configured")
        return False


class ResendMailer:
    def __init__(self, api_key: str, sender: str) -> None:
        self._api_key = api_key
        self._sender = sender

    async def send(self, email: Email) -> bool:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Idempotency-Key": email.idempotency_key,
                },
                json={
                    "from": self._sender,
                    "to": [email.to],
                    "subject": email.subject,
                    "text": email.text,
                },
            )
        if 400 <= response.status_code < 500 and response.status_code != 429:
            # A bad address or an unverified sender will not fix itself on retry.
            logger.warning("email refused status=%s", response.status_code)
            return False
        response.raise_for_status()
        return True


def build_mailer(settings: Settings) -> Mailer:
    if settings.resend_api_key:
        return ResendMailer(settings.resend_api_key, settings.mail_from)
    return NoMailer()
