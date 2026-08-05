"""Pluggable outbound email.

Logs the message instead of sending when no provider is configured — the
app (and its tests) stay fully functional with zero external signup.
Set RESEND_API_KEY to actually deliver mail via Resend's free tier.
"""

import logging

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

# Resend's shared sandbox sender — works with no domain verification.
# Swap for a verified "from" address once a real domain is set up.
FROM_ADDRESS = "CodeIntelli <onboarding@resend.dev>"


async def send_email(to: str, subject: str, body: str) -> None:
    settings = get_settings()
    if not settings.resend_api_key:
        logger.info("email_not_sent (no RESEND_API_KEY configured) to=%s subject=%s\n%s", to, subject, body)
        return

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {settings.resend_api_key}"},
            json={"from": FROM_ADDRESS, "to": [to], "subject": subject, "text": body},
        )
        if resp.status_code >= 400:
            logger.error("email_send_failed to=%s status=%s body=%s", to, resp.status_code, resp.text)
