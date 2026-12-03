"""Gamma API client — market & event discovery (https://gamma-api.polymarket.com).

All methods are plain public GETs; no authentication is involved.
"""

from typing import Any

from ..http import PolymarketHttp
from ..normalize import normalize_event, normalize_market

_PASS_THROUGH_KEYS = (
    "id",
    "slug",
    "title",
    "description",
    "startDate",
    "endDate",
    "icon",
    "volume",
    "volume24hr",
    "liquidity",
    "active",
    "closed",
)


class GammaClient:
    def __init__(self, http: PolymarketHttp, base_url: str) -> None:
        self._http = http
        self._base = base_url

    async def list_markets(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
        active: bool | None = None,
        closed: bool | None = None,
        order: str | None = None,
        ascending: bool = False,
        tag_id: int | None = None,
        slug: str | None = None,
    ) -> list[dict[str, Any]]:
        """GET /markets — filtered, sorted market list (offset pagination).

        Gamma's ``ascending`` defaults to true when omitted, which puts
        zero-volume markets first for volume sorts — so always send it.
        """
        raw = await self._http.get_json(
            self._base,
            "/markets",
            {
                "limit": limit,
                "offset": offset,
                "active": _bool(active),
                "closed": _bool(closed),
                "order": order,
                "ascending": _bool(ascending),
                "tag_id": tag_id,
                "slug": slug,
            },
        )
        return [normalize_market(m) for m in _as_list(raw)]

    async def get_market(self, market_id_or_slug: str) -> dict[str, Any]:
        """GET /markets/{id} or /markets/slug/{slug} — digits are treated as an id."""
        if market_id_or_slug.isdigit():
            raw = await self._http.get_json(
                self._base, f"/markets/{market_id_or_slug}"
            )
        else:
            raw = await self._http.get_json(
                self._base, f"/markets/slug/{market_id_or_slug}"
            )
        return normalize_market(raw)

    async def list_events(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
        active: bool | None = None,
        closed: bool | None = None,
        order: str | None = None,
        ascending: bool = False,
        tag_id: int | None = None,
        slug: str | None = None,
    ) -> list[dict[str, Any]]:
        """GET /events — filtered event list, each event nests its markets."""
        raw = await self._http.get_json(
            self._base,
            "/events",
            {
                "limit": limit,
                "offset": offset,
                "active": _bool(active),
                "closed": _bool(closed),
                "order": order,
                "ascending": _bool(ascending),
                "tag_id": tag_id,
                "slug": slug,
            },
        )
        return [normalize_event(e) for e in _as_list(raw)]

    async def get_event(self, event_id_or_slug: str) -> dict[str, Any]:
        """GET /events/{id} or /events/slug/{slug} — digits are treated as an id."""
        if event_id_or_slug.isdigit():
            raw = await self._http.get_json(self._base, f"/events/{event_id_or_slug}")
        else:
            raw = await self._http.get_json(
                self._base, f"/events/slug/{event_id_or_slug}"
            )
        return normalize_event(raw)

    async def search(self, query: str) -> dict[str, Any]:
        """GET /public-search — free-text search across events, tags, and profiles."""
        raw = await self._http.get_json(
            self._base, "/public-search", {"q": query}
        )
        if not isinstance(raw, dict):
            return {"events": [], "tags": [], "profiles": []}
        return {
            "events": [
                _compact(e)
                for e in (raw.get("events") or [])
                if isinstance(e, dict)
            ],
            "tags": [
                {"id": t.get("id"), "slug": t.get("slug"), "label": t.get("label")}
                for t in (raw.get("tags") or [])
                if isinstance(t, dict)
            ],
            "profiles": raw.get("profiles") or [],
        }

    async def list_tags(self, *, limit: int = 50) -> list[dict[str, Any]]:
        """GET /tags — category tags usable as ``tag_id`` filters."""
        raw = await self._http.get_json(self._base, "/tags", {"limit": limit})
        return [
            {"id": t.get("id"), "slug": t.get("slug"), "label": t.get("label")}
            for t in _as_list(raw)
            if isinstance(t, dict)
        ]


def _as_list(raw: Any) -> list[Any]:
    return raw if isinstance(raw, list) else []


def _compact(item: dict[str, Any]) -> dict[str, Any]:
    """Search results are already big; keep the identity + headline stat fields."""
    return {key: item.get(key) for key in _PASS_THROUGH_KEYS if item.get(key) is not None}


def _bool(value: bool | None) -> str | None:
    """Gamma expects lowercase boolean query params."""
    return None if value is None else str(value).lower()
