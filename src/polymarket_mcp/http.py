"""Shared async HTTP layer for the Polymarket public APIs.

One process-wide ``httpx.AsyncClient`` is created lazily and reused by all
client modules. Failures raise :class:`ApiError`, whose message is written for
the calling model: it states what went wrong and how to recover.
"""

import asyncio
import logging
from typing import Any

import httpx
from mcp.server.mcpserver.exceptions import ToolError

from .config import MAX_RETRIES_ON_429, REQUEST_TIMEOUT_SECONDS, USER_AGENT

logger = logging.getLogger(__name__)


class ApiError(ToolError):
    """An upstream API call failed.

    Subclasses the SDK's ToolError so the message reaches the calling model
    (unexpected exceptions are masked to a generic string by MCPServer).
    The message is model-readable and carries a recovery hint.
    """

    def __init__(self, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class PolymarketHttp:
    """Thin wrapper over one shared AsyncClient with 429 backoff and error shaping."""

    def __init__(self) -> None:
        self._client = httpx.AsyncClient(
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            timeout=REQUEST_TIMEOUT_SECONDS,
            follow_redirects=True,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def get_json(
        self, base_url: str, path: str, params: dict[str, Any] | None = None
    ) -> Any:
        """GET ``base_url + path`` with cleaned params and return the parsed JSON body."""
        url = f"{base_url.rstrip('/')}{path}"
        attempt = 0
        while True:
            try:
                response = await self._client.get(url, params=_clean_params(params))
            except httpx.TimeoutException as exc:
                raise ApiError(
                    f"Request to {url} timed out after {REQUEST_TIMEOUT_SECONDS:.0f}s. "
                    "Retry, or ask for a smaller page (lower limit)."
                ) from exc
            except httpx.HTTPError as exc:
                raise ApiError(
                    f"Network error calling {url}: {exc}. The API may be briefly "
                    "unavailable; retry shortly."
                ) from exc

            if response.status_code == 429 and attempt < MAX_RETRIES_ON_429:
                delay = _retry_after_seconds(response, attempt)
                logger.info("429 from %s; retrying in %.1fs", url, delay)
                await asyncio.sleep(delay)
                attempt += 1
                continue

            if response.status_code >= 400:
                raise ApiError(
                    f"HTTP {response.status_code} from {url}: {_error_detail(response)}",
                    status=response.status_code,
                )

            try:
                return response.json()
            except ValueError as exc:
                raise ApiError(
                    f"Non-JSON response from {url}: {response.text[:200]!r}. "
                    "The endpoint may be misconfigured; retry shortly."
                ) from exc


_http: PolymarketHttp | None = None


def get_http() -> PolymarketHttp:
    """Lazily create the process-wide HTTP client."""
    global _http
    if _http is None:
        _http = PolymarketHttp()
    return _http


def _clean_params(params: dict[str, Any] | None) -> dict[str, Any] | None:
    """Drop None values so optional parameters are simply omitted from the query string."""
    if params is None:
        return None
    return {key: value for key, value in params.items() if value is not None}


def _retry_after_seconds(response: httpx.Response, attempt: int) -> float:
    header = response.headers.get("Retry-After")
    try:
        return max(float(header), 0.5)
    except (TypeError, ValueError):
        return 1.0 + attempt


def _error_detail(response: httpx.Response) -> str:
    """Extract a short, model-readable error message from an upstream error response."""
    try:
        body = response.json()
    except ValueError:
        return response.text[:300] or "(empty body)"

    if isinstance(body, dict):
        for key in ("error", "message", "detail"):
            if key in body and body[key]:
                code = body.get("code", "n/a")
                return f"{body[key]} (code={code})"[:300]
        return str(body)[:300]
    return str(body)[:300]
