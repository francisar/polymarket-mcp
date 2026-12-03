"""Normalization helpers for Polymarket API payloads.

Gamma returns several fields as JSON-encoded *strings* rather than arrays:

    "outcomes":      "[\"Yes\", \"No\"]"
    "outcomePrices": "[\"0.085\", \"0.915\"]"
    "clobTokenIds":  "[\"12345...\", \"67890...\"]"

Market ``version`` matters for token ids: ``v1`` markets carry the encoded
``clobTokenIds`` string, ``v2`` markets carry a plain ``positionIds`` array.
Everywhere downstream we expose parsed values only, under stable field names.
"""

import json
from typing import Any


def parse_json_string_field(value: Any) -> Any:
    """Parse a JSON-encoded string field into its structure; pass through non-strings."""
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def _as_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def normalize_market(market: dict[str, Any]) -> dict[str, Any]:
    """Compact, model-friendly view of a Gamma market.

    ``tokenIds`` is index-aligned with ``outcomes`` (index 0 = first outcome,
    conventionally YES) and is what the CLOB tools expect as ``token_id``.
    """
    version = market.get("version") or "v1"
    if version == "v2":
        token_ids = market.get("positionIds") or []
    else:
        token_ids = parse_json_string_field(market.get("clobTokenIds")) or []

    normalized: dict[str, Any] = {
        "id": str(market.get("id")) if market.get("id") is not None else None,
        "question": market.get("question") or market.get("slug"),
        "slug": market.get("slug"),
        "conditionId": market.get("conditionId") or market.get("condition_id"),
        "version": version,
        "outcomes": parse_json_string_field(market.get("outcomes")) or [],
        "outcomePrices": [
            _as_float(p)
            for p in (parse_json_string_field(market.get("outcomePrices")) or [])
        ],
        "tokenIds": token_ids,
        "active": market.get("active"),
        "closed": market.get("closed"),
        "endDate": market.get("endDate") or market.get("end_date"),
        "volume": _as_float(market.get("volume")),
        "volume24hr": _as_float(market.get("volume24hr") or market.get("volume_24hr")),
        "liquidity": _as_float(market.get("liquidity")),
        "negRisk": (
            market.get("negRisk") if "negRisk" in market else market.get("neg_risk")
        ),
    }
    return {key: value for key, value in normalized.items() if value is not None}


def normalize_event(event: dict[str, Any]) -> dict[str, Any]:
    """Compact view of a Gamma event, with nested markets reduced to chainable fields."""
    nested = [
        {
            "id": str(m.get("id")) if m.get("id") is not None else None,
            "question": m.get("question") or m.get("slug"),
            "slug": m.get("slug"),
            "conditionId": m.get("conditionId") or m.get("condition_id"),
            "outcomes": parse_json_string_field(m.get("outcomes")) or [],
            "outcomePrices": [
                _as_float(p)
                for p in (parse_json_string_field(m.get("outcomePrices")) or [])
            ],
            "tokenIds": _token_ids_for(m),
        }
        for m in (event.get("markets") or [])
    ]

    normalized: dict[str, Any] = {
        "id": str(event.get("id")) if event.get("id") is not None else None,
        "title": event.get("title") or event.get("slug"),
        "slug": event.get("slug"),
        "description": event.get("description"),
        "startDate": event.get("startDate") or event.get("start_date"),
        "endDate": event.get("endDate") or event.get("end_date"),
        "volume": _as_float(event.get("volume")),
        "volume24hr": _as_float(event.get("volume24hr") or event.get("volume_24hr")),
        "liquidity": _as_float(event.get("liquidity")),
        "active": event.get("active"),
        "closed": event.get("closed"),
        "markets": nested,
    }
    return {key: value for key, value in normalized.items() if value is not None}


def _token_ids_for(market: dict[str, Any]) -> list[Any]:
    if (market.get("version") or "v1") == "v2":
        return market.get("positionIds") or []
    return parse_json_string_field(market.get("clobTokenIds")) or []
