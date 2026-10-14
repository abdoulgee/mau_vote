"""Optional Cloudflare Turnstile check (D14a) on registration and check-in.

Off unless MV_TURNSTILE_SECRET is set. It slows down scripted mass
registrations and code guessing; it is not an identity check.
"""

import json
import logging
import urllib.parse
import urllib.request

from app.core.config import get_settings
from app.core.errors import AppError

logger = logging.getLogger("app.turnstile")
VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


def require_human(token: str | None, ip: str | None) -> None:
    secret = get_settings().turnstile_secret
    if not secret:
        return
    if not token:
        raise AppError(400, "HUMAN_CHECK_REQUIRED", "Please complete the security check.")
    data = urllib.parse.urlencode({"secret": secret, "response": token, "remoteip": ip or ""})
    try:
        with urllib.request.urlopen(VERIFY_URL, data=data.encode(), timeout=5) as response:
            ok = json.load(response).get("success") is True
    except OSError:
        # Fail closed would block every voter if Cloudflare is unreachable;
        # fail open but log it (rate limits still apply).
        logger.warning("turnstile unreachable; allowing request")
        return
    if not ok:
        raise AppError(400, "HUMAN_CHECK_FAILED", "The security check failed. Please try again.")
