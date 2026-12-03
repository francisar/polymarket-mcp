"""CLOB API client — public order-book reads (https://clob.polymarket.com).

These endpoints take a CLOB ``token_id`` (an outcome token id from Gamma's
``clobTokenIds``/``positionIds``), never a slug or condition id. Trading
endpoints are out of scope for this server.
"""

from typing import Any

from ..http import PolymarketHttp


class ClobClient:
    def __init__(self, http: PolymarketHttp, base_url: str) -> None:
        self._http = http
        self._base = base_url

    async def get_order_book(self, token_id: str) -> dict[str, Any]:
        """GET /book — full order book; best bid/ask are the last entries of each side."""
        raw = await self._http.get_json(
            self._base, "/book", {"token_id": token_id}
        )
        if not isinstance(raw, dict):
            return raw
        bids = _levels(raw.get("bids"))
        asks = _levels(raw.get("asks"))
        return {
            "market": raw.get("market"),
            "asset_id": raw.get("asset_id"),
            "bids": bids,
            "asks": asks,
            "best_bid": bids[-1]["price"] if bids else None,
            "best_ask": asks[-1]["price"] if asks else None,
            "spread": _spread(bids, asks),
            "tick_size": raw.get("tick_size"),
            "min_order_size": raw.get("min_order_size"),
            "neg_risk": raw.get("neg_risk"),
            "last_trade_price": raw.get("last_trade_price"),
        }

    async def get_price(self, token_id: str, side: str) -> dict[str, Any]:
        """GET /price — side=BUY returns the best ask, side=SELL the best bid."""
        raw = await self._http.get_json(
            self._base, "/price", {"token_id": token_id, "side": side.upper()}
        )
        return raw if isinstance(raw, dict) else {"price": raw}

    async def get_midpoint(self, token_id: str) -> dict[str, Any]:
        """GET /midpoint — (best bid + best ask) / 2; 0.5 placeholder if never traded."""
        raw = await self._http.get_json(self._base, "/midpoint", {"token_id": token_id})
        return raw if isinstance(raw, dict) else {"mid": raw}


def _levels(entries: Any) -> list[dict[str, Any]]:
    levels: list[dict[str, Any]] = []
    for entry in entries or []:
        if isinstance(entry, dict):
            levels.append(
                {
                    "price": float(entry.get("price", 0)),
                    "size": float(entry.get("size", 0)),
                }
            )
    return levels


def _spread(bids: list[dict[str, Any]], asks: list[dict[str, Any]]) -> float | None:
    if not bids or not asks:
        return None
    return round(asks[-1]["price"] - bids[-1]["price"], 6)
