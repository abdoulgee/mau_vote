import logging
import re
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.config import get_settings

logger = logging.getLogger("app.request")

_UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_INBOUND_REQUEST_ID = re.compile(r"^[0-9a-fA-F]{32}$|^[0-9a-fA-F-]{36}$")


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Request id, Origin check, security headers and a body-free access log."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        inbound = request.headers.get("x-request-id", "")
        request_id = uuid.UUID(inbound) if _INBOUND_REQUEST_ID.match(inbound) else uuid.uuid4()
        request.state.request_id = request_id
        started = time.perf_counter()

        response = self._check_origin(request)
        if response is None:
            response = await call_next(request)

        response.headers["X-Request-ID"] = str(request_id)
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        if not request.url.path.startswith("/api/docs"):
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; frame-ancestors 'none'"
            )

        # Path only: query strings may carry search terms such as matric numbers,
        # and request bodies are never logged.
        logger.info(
            "request",
            extra={
                "request_id": str(request_id),
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            },
        )
        return response

    @staticmethod
    def _check_origin(request: Request) -> Response | None:
        # Browsers send Origin on cross-site and same-site POSTs. A mismatching
        # Origin on a state-changing request is refused outright; this protects
        # the unauthenticated endpoints (login, reset) that have no CSRF token.
        if request.method not in _UNSAFE_METHODS:
            return None
        origin = request.headers.get("origin")
        if origin is None or origin == get_settings().app_origin.rstrip("/"):
            return None
        return JSONResponse(
            {
                "error": {
                    "code": "BAD_ORIGIN",
                    "message": "Cross-site request refused.",
                    "details": {},
                }
            },
            status_code=403,
        )
