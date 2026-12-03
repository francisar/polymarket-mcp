"""Data API v2 client — user positions, trades, activity, boards
(https://data-api.polymarket.com, all under /v2).

Pagination here is cursor-only: pass ``next_cursor`` from a previous response
as ``cursor``. Sending an offset raises HTTP 400.
"""

from typing import Any

from ..http import PolymarketHttp

_STATUSES = ("OPEN", "REDEEMABLE", "REDEEMABLE_LOST", "MERGEABLE", "CLOSED")
_POSITION_SORTS = (
    "CURRENT_VALUE",
    "PRICE",
    "TOKENS",
    "UNREALIZED_PNL",
    "REALIZED_PNL",
    "TOTAL_PNL",
    "TIMESTAMP",
)


class DataApiClient:
    def __init__(self, http: PolymarketHttp, base_url: str) -> None:
        self._http = http
        self._base = base_url

    async def get_positions(
        self,
        *,
        user: str,
        condition: str | None = None,
        status: str = "OPEN",
        sort_by: str = "CURRENT_VALUE",
        sort_direction: str | None = None,
        limit: int = 20,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        """GET /v2/positions — one user's positions (``user`` = Polymarket proxy wallet)."""
        raw = await self._http.get_json(
            f"{self._base}/v2",
            "/positions",
            {
                "user": user,
                "condition": condition,
                "status": status.upper(),
                "sortBy": sort_by.upper(),
                "sortDirection": sort_direction.upper() if sort_direction else None,
                "limit": limit,
                "cursor": cursor,
            },
        )
        return _envelope(raw)

    async def get_trades(
        self,
        *,
        user: str | None = None,
        condition: str | None = None,
        side: str | None = None,
        taker_only: bool = True,
        limit: int = 20,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        """GET /v2/trades — trades by user (proxy wallet) and/or by market condition id."""
        raw = await self._http.get_json(
            f"{self._base}/v2",
            "/trades",
            {
                "user": user,
                "condition": condition,
                "side": side.upper() if side else None,
                "takerOnly": taker_only,
                "limit": limit,
                "cursor": cursor,
            },
        )
        return _envelope(raw)

    async def get_activity(
        self,
        *,
        user: str,
        activity_type: str | None = None,
        side: str | None = None,
        limit: int = 20,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        """GET /v2/activity — on-chain + trade activity feed (TRADE/SPLIT/MERGE/REDEEM/...)."""
        raw = await self._http.get_json(
            f"{self._base}/v2",
            "/activity",
            {
                "user": user,
                "type": activity_type.upper() if activity_type else None,
                "side": side.upper() if side else None,
                "limit": limit,
                "cursor": cursor,
            },
        )
        return _envelope(raw)

    async def get_holders(
        self,
        *,
        condition_id: str,
        limit: int = 20,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        """GET /v2/holders — top holders for up to 20 condition ids (CSV)."""
        raw = await self._http.get_json(
            f"{self._base}/v2",
            "/holders",
            {"condition": condition_id, "limit": limit, "cursor": cursor},
        )
        return _envelope(raw)

    async def get_value(self, *, user: str) -> dict[str, Any]:
        """GET /v2/value — user's USDC portfolio value marked to market."""
        raw = await self._http.get_json(
            f"{self._base}/v2", "/value", {"user": user}
        )
        # Response shape: {data: {proxy_wallet, value}}
        body = raw.get("data") if isinstance(raw, dict) and "data" in raw else raw
        return body if isinstance(body, dict) else {"value": body}

    async def get_leaderboard(
        self,
        *,
        time_period: str = "all",
        sort_by: str = "PNL",
        category: str | None = None,
        limit: int = 20,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        """GET /v2/leaderboard — trader rankings by PnL or volume."""
        raw = await self._http.get_json(
            f"{self._base}/v2",
            "/leaderboard",
            {
                "time_period": time_period.lower(),
                "sort_by": sort_by.upper(),
                "category": category,
                "limit": limit,
                "cursor": cursor,
            },
        )
        return _envelope(raw)

    async def get_price_history(
        self,
        *,
        token_id: str,
        interval: str | None = None,
        start: int | None = None,
        end: int | None = None,
        bucket_seconds: int | None = None,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        """GET /v2/prices-history — price series; ``interval`` or a ≤15-day start/end window."""
        raw = await self._http.get_json(
            f"{self._base}/v2",
            "/prices-history",
            {
                "token_id": token_id,
                "interval": interval,
                "start": start,
                "end": end,
                "bucket_seconds": bucket_seconds,
                "cursor": cursor,
            },
        )
        return _envelope(raw)


def _envelope(raw: Any) -> dict[str, Any]:
    """Normalize the v2 envelope ``{data, pagination{has_more, next_cursor}}``."""
    if isinstance(raw, dict):
        data = raw.get("data")
        pagination = raw.get("pagination") or {}
        return {
            "data": data if data is not None else [],
            "has_more": pagination.get("has_more", False),
            "next_cursor": pagination.get("next_cursor"),
        }
    return {"data": raw if isinstance(raw, list) else [], "has_more": False, "next_cursor": None}
