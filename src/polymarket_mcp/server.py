"""MCP server definition: the MCPServer app plus all 16 read-only tools.

Tools are thin adapters: they validate/shape arguments, call one client method,
and return compact JSON text. Descriptions are written for the calling model —
they carry the parameter semantics and the gotchas (``token_id`` vs slug,
proxy-wallet ``user``, cursor-only pagination).
"""

import json
from typing import Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from starlette.requests import Request
from starlette.responses import JSONResponse

from .clients.clob import ClobClient
from .clients.data_api import DataApiClient
from .clients.gamma import GammaClient
from .config import (
    CLOB_API_BASE,
    DATA_API_BASE,
    DEFAULT_LIMIT,
    GAMMA_API_BASE,
    MAX_LIMIT,
)
from .http import ApiError, get_http
from . import __version__

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=True)

server = MCPServer(
    name="polymarket",
    title="Polymarket (read-only)",
    instructions=(
        "Read-only access to Polymarket prediction markets. Typical chains: "
        "search_markets / list_markets / list_events -> get_market / get_event "
        "(these return conditionId and tokenIds) -> get_order_book / get_price / "
        "get_midpoint / get_price_history using a tokenId. CLOB tools take a "
        "CLOB outcome token id (tokenIds in market responses), never a slug or "
        "condition id. For user-data tools, `user` is the Polymarket profile "
        "wallet address (proxy wallet, 0x...) shown on polymarket.com. "
        "There are no trading tools; everything is read-only."
    ),
)

_clients: tuple[GammaClient, ClobClient, DataApiClient] | None = None


def _get_clients() -> tuple[GammaClient, ClobClient, DataApiClient]:
    global _clients
    if _clients is None:
        http = get_http()
        _clients = (
            GammaClient(http, GAMMA_API_BASE),
            ClobClient(http, CLOB_API_BASE),
            DataApiClient(http, DATA_API_BASE),
        )
    return _clients


def _clamp(limit: int) -> int:
    return max(1, min(int(limit), MAX_LIMIT))


def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


@server.custom_route("/health", methods=["GET"])
async def _health(request: Request) -> JSONResponse:
    """Plain-HTTP liveness check for the Streamable HTTP transport (GET /health)."""
    return JSONResponse({"status": "ok", "server": "polymarket-mcp", "version": __version__})


# ---------------------------------------------------------------------------
# Discovery — Gamma API
# ---------------------------------------------------------------------------


@server.tool(annotations=READ_ONLY)
async def search_markets(q: str) -> str:
    """Search Polymarket by free-text query (markets, events, tags, profiles).

    Use this when you know topic keywords but not the exact slug. Results
    include event identity fields (id, slug, title, volume). Feed a slug or id
    into get_market / get_event for details, then use tokenIds for order-book
    tools.
    """
    gamma, _, _ = _get_clients()
    query = q.strip()
    if not query:
        raise ApiError("Query `q` is empty. Pass search keywords, e.g. 'fed rates'.")
    return _json(await gamma.search(query))


@server.tool(annotations=READ_ONLY)
async def list_markets(
    active: bool = True,
    closed: bool = False,
    order: str = "volume24hr",
    ascending: bool = False,
    tag_id: int | None = None,
    limit: int = DEFAULT_LIMIT,
    offset: int = 0,
) -> str:
    """List markets with filters and sorting (offset pagination).

    order: one of volume24hr | volume | liquidity | startDate | endDate |
    competitive. tag_id comes from list_tags. Each market includes conditionId
    and tokenIds (index-aligned with outcomes; index 0 = first outcome,
    conventionally YES) — feed a tokenId into the order-book tools.
    """
    gamma, _, _ = _get_clients()
    return _json(
        await gamma.list_markets(
            limit=_clamp(limit),
            offset=max(offset, 0),
            active=active,
            closed=closed,
            order=order,
            ascending=ascending,
            tag_id=tag_id,
        )
    )


@server.tool(annotations=READ_ONLY)
async def get_market(market: str) -> str:
    """Get one market by numeric Gamma id or by slug (e.g. 'fed-raises-rates-in-december').

    Returns conditionId plus parsed tokenIds — pass a tokenId to
    get_order_book / get_price / get_midpoint / get_price_history.
    """
    gamma, _, _ = _get_clients()
    value = market.strip()
    if not value:
        raise ApiError("`market` is empty. Pass a numeric market id or a slug.")
    return _json(await gamma.get_market(value))


@server.tool(annotations=READ_ONLY)
async def list_events(
    active: bool = True,
    closed: bool = False,
    order: str = "volume24hr",
    ascending: bool = False,
    tag_id: int | None = None,
    limit: int = DEFAULT_LIMIT,
    offset: int = 0,
) -> str:
    """List events (groups of related markets) with filters and sorting.

    order: volume24hr | volume | liquidity | startDate | endDate | competitive.
    Each event nests its markets with conditionId and tokenIds.
    """
    gamma, _, _ = _get_clients()
    return _json(
        await gamma.list_events(
            limit=_clamp(limit),
            offset=max(offset, 0),
            active=active,
            closed=closed,
            order=order,
            ascending=ascending,
            tag_id=tag_id,
        )
    )


@server.tool(annotations=READ_ONLY)
async def get_event(event: str) -> str:
    """Get one event (with its nested markets) by numeric id or by slug."""
    gamma, _, _ = _get_clients()
    value = event.strip()
    if not value:
        raise ApiError("`event` is empty. Pass a numeric event id or a slug.")
    return _json(await gamma.get_event(value))


@server.tool(annotations=READ_ONLY)
async def list_tags(limit: int = 50) -> str:
    """List category tags; a tag's numeric id can be used as `tag_id` in list_markets / list_events."""
    gamma, _, _ = _get_clients()
    return _json(await gamma.list_tags(limit=_clamp(limit)))


# ---------------------------------------------------------------------------
# Market data — CLOB API
# ---------------------------------------------------------------------------


@server.tool(annotations=READ_ONLY)
async def get_order_book(token_id: str) -> str:
    """Full live order book for one outcome token, with best bid/ask and spread computed.

    `token_id` is a CLOB outcome token id — take it from tokenIds in
    get_market / list_markets responses (NOT a slug, NOT a conditionId).
    bids/asks are sorted worst→best, so the best entries are last.
    """
    _, clob, _ = _get_clients()
    return _json(await clob.get_order_book(token_id.strip()))


@server.tool(annotations=READ_ONLY)
async def get_price(token_id: str, side: Literal["BUY", "SELL"]) -> str:
    """Best current price for one outcome token.

    side=BUY returns the best ask (what you'd pay to buy); side=SELL returns
    the best bid (what you'd receive when selling). `token_id` is a CLOB
    outcome token id from market responses' tokenIds.
    """
    _, clob, _ = _get_clients()
    return _json(await clob.get_price(token_id.strip(), side))


@server.tool(annotations=READ_ONLY)
async def get_midpoint(token_id: str) -> str:
    """Midpoint price ((best bid + best ask) / 2) for one outcome token.

    `token_id` is a CLOB outcome token id from market responses' tokenIds.
    Returns a 0.5 placeholder if the token has never traded.
    """
    _, clob, _ = _get_clients()
    return _json(await clob.get_midpoint(token_id.strip()))


# ---------------------------------------------------------------------------
# Users & history — Data API v2
# ---------------------------------------------------------------------------


@server.tool(annotations=READ_ONLY)
async def get_price_history(
    token_id: str,
    interval: str | None = None,
    start: int | None = None,
    end: int | None = None,
    bucket_seconds: int | None = None,
    limit: int = 200,
) -> str:
    """Historical price series for one outcome token (points of {timestamp, price}).

    Either pass `interval` (e.g. 1h | 6h | 1d | 1w | 1M | max) or a `start`/`end`
    pair of epoch seconds spanning at most 15 days; when both are given
    start/end wins. `bucket_seconds` (60–86400) controls point spacing.
    `token_id` is a CLOB outcome token id from market responses' tokenIds.
    """
    _, _, data = _get_clients()
    if not interval and not (start and end):
        raise ApiError(
            "Provide either `interval` (e.g. '1d') or both `start` and `end` "
            "(epoch seconds, span ≤ 15 days)."
        )
    envelope = await data.get_price_history(
        token_id=token_id.strip(),
        interval=interval,
        start=start,
        end=end,
        bucket_seconds=bucket_seconds,
    )
    points = envelope.get("data") or []
    return _json({**envelope, "data": points[-_clamp(limit):]})


@server.tool(annotations=READ_ONLY)
async def get_positions(
    user: str,
    status: Literal["OPEN", "REDEEMABLE", "REDEEMABLE_LOST", "MERGEABLE", "CLOSED"] = "OPEN",
    sort_by: Literal[
        "CURRENT_VALUE",
        "PRICE",
        "TOKENS",
        "UNREALIZED_PNL",
        "REALIZED_PNL",
        "TOTAL_PNL",
        "TIMESTAMP",
    ] = "CURRENT_VALUE",
    sort_direction: Literal["ASC", "DESC"] | None = None,
    limit: int = DEFAULT_LIMIT,
    cursor: str | None = None,
) -> str:
    """A Polymarket user's token positions with current value and PnL.

    `user` is the profile wallet address (the proxy wallet shown on
    polymarket.com, 0x...) — not necessarily the signing EOA. Page with
    cursor=next_cursor from the previous call; the API rejects offset paging.
    """
    _, _, data = _get_clients()
    return _json(
        await data.get_positions(
            user=user.strip(),
            status=status,
            sort_by=sort_by,
            sort_direction=sort_direction,
            limit=_clamp(limit),
            cursor=cursor,
        )
    )


@server.tool(annotations=READ_ONLY)
async def get_user_trades(
    user: str | None = None,
    condition_id: str | None = None,
    side: Literal["BUY", "SELL"] | None = None,
    taker_only: bool = True,
    limit: int = DEFAULT_LIMIT,
    cursor: str | None = None,
) -> str:
    """Trade history filtered by user and/or market.

    Provide at least one of `user` (profile wallet address) or `condition_id`
    (market conditionId from get_market). `size` is in shares and `price` is
    USDC in the 0–1 range. taker_only=True excludes maker-side fills.
    """
    _, _, data = _get_clients()
    if not user and not condition_id:
        raise ApiError(
            "Provide at least one of `user` (profile wallet address) or "
            "`condition_id` (market conditionId from get_market)."
        )
    return _json(
        await data.get_trades(
            user=user.strip() if user else None,
            condition=condition_id,
            side=side,
            taker_only=taker_only,
            limit=_clamp(limit),
            cursor=cursor,
        )
    )


@server.tool(annotations=READ_ONLY)
async def get_user_activity(
    user: str,
    type: str | None = None,
    side: Literal["BUY", "SELL"] | None = None,
    limit: int = DEFAULT_LIMIT,
    cursor: str | None = None,
) -> str:
    """A user's activity feed: TRADE | SPLIT | MERGE | REDEEM | CONVERSION | REWARD | DEPOSIT | WITHDRAWAL.

    `user` is the profile wallet address (proxy wallet, 0x...). Omit `type`
    for the combined feed. Page with cursor=next_cursor.
    """
    _, _, data = _get_clients()
    return _json(
        await data.get_activity(
            user=user.strip(),
            activity_type=type,
            side=side,
            limit=_clamp(limit),
            cursor=cursor,
        )
    )


@server.tool(annotations=READ_ONLY)
async def get_holders(
    condition_id: str,
    limit: int = DEFAULT_LIMIT,
    cursor: str | None = None,
) -> str:
    """Top holders for a market — `condition_id` is the market conditionId from get_market.

    Results are grouped per outcome token with holder wallet, amount, and
    (optionally) average price. Up to 20 comma-separated condition ids are
    accepted in one call.
    """
    _, _, data = _get_clients()
    return _json(
        await data.get_holders(
            condition_id=condition_id.strip(),
            limit=_clamp(limit),
            cursor=cursor,
        )
    )


@server.tool(annotations=READ_ONLY)
async def get_portfolio_value(user: str) -> str:
    """A user's total USDC portfolio value marked to market.

    `user` is the profile wallet address (proxy wallet, 0x...). Combine with
    get_positions for a breakdown.
    """
    _, _, data = _get_clients()
    return _json(await data.get_value(user=user.strip()))


@server.tool(annotations=READ_ONLY)
async def get_leaderboard(
    time_period: Literal["day", "week", "month", "all"] = "all",
    sort_by: Literal["PNL", "VOLUME"] = "PNL",
    category: str | None = None,
    limit: int = DEFAULT_LIMIT,
    cursor: str | None = None,
) -> str:
    """Trader leaderboard rankings by PnL or volume.

    time_period: day | week | month | all. category examples: overall, sports,
    crypto, politics; omit for overall. Rows carry rank, user_id, user_name,
    pnl, volume.
    """
    _, _, data = _get_clients()
    return _json(
        await data.get_leaderboard(
            time_period=time_period,
            sort_by=sort_by,
            category=category,
            limit=_clamp(limit),
            cursor=cursor,
        )
    )
