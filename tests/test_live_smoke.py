"""Live smoke tests — hit Polymarket production read-only APIs (no auth, all GETs).

These verify the client layer against real upstream data, including the
JSON-encoded-string normalization and the token-id chain into CLOB endpoints.
"""

import pytest

from polymarket_mcp.clients.clob import ClobClient
from polymarket_mcp.clients.data_api import DataApiClient
from polymarket_mcp.clients.gamma import GammaClient
from polymarket_mcp.config import CLOB_API_BASE, DATA_API_BASE, GAMMA_API_BASE
from polymarket_mcp.http import ApiError, PolymarketHttp


@pytest.fixture
async def http():
    client = PolymarketHttp()
    yield client
    await client.aclose()


@pytest.fixture
def gamma(http):
    return GammaClient(http, GAMMA_API_BASE)


@pytest.fixture
def clob(http):
    return ClobClient(http, CLOB_API_BASE)


@pytest.fixture
def data(http):
    return DataApiClient(http, DATA_API_BASE)


async def _pick_market(gamma, *, with_slug=True):
    """A currently active, high-volume market that has tokenIds (and a slug)."""
    markets = await gamma.list_markets(limit=10, active=True, closed=False, order="volume24hr")
    assert markets, "expected at least one active market from Gamma"
    for market in markets:
        if market.get("tokenIds") and (market.get("slug") or not with_slug):
            return market
    pytest.fail(f"no active market with tokenIds found in top 10: {markets[:2]}")


async def test_list_markets_normalization(gamma):
    market = await _pick_market(gamma)
    assert isinstance(market["outcomes"], list) and market["outcomes"]
    assert isinstance(market["outcomePrices"], list)
    assert all(isinstance(t, str) and t for t in market["tokenIds"])
    assert market["conditionId"]


async def test_get_market_roundtrip(gamma):
    market = await _pick_market(gamma)
    fetched = await gamma.get_market(market["slug"])
    assert fetched["slug"] == market["slug"]
    assert fetched["conditionId"] == market["conditionId"]
    assert fetched["tokenIds"] == market["tokenIds"]


async def test_get_market_unknown_slug_raises(gamma):
    with pytest.raises(ApiError):
        await gamma.get_market("this-slug-should-never-exist-xyz-000")


async def test_events_roundtrip(gamma):
    events = await gamma.list_events(limit=5, active=True, closed=False, order="volume24hr")
    assert events, "expected at least one active event"
    event = events[0]
    fetched = await gamma.get_event(event["id"])
    assert fetched["id"] == event["id"]
    assert isinstance(fetched["markets"], list)


async def test_search(gamma):
    result = await gamma.search("bitcoin")
    assert isinstance(result.get("events"), list)


async def test_list_tags(gamma):
    tags = await gamma.list_tags(limit=10)
    assert tags and tags[0]["id"] is not None


async def test_order_book(clob, gamma):
    market = await _pick_market(gamma)
    book = await clob.get_order_book(market["tokenIds"][0])
    assert book["asset_id"] == market["tokenIds"][0]
    if book["bids"] and book["asks"]:
        assert book["best_bid"] is not None and book["best_ask"] is not None
        assert book["spread"] is not None and book["spread"] >= 0


async def test_price_and_midpoint(clob, gamma):
    market = await _pick_market(gamma)
    price = await clob.get_price(market["tokenIds"][0], "BUY")
    assert 0 <= float(price["price"]) <= 1
    mid = await clob.get_midpoint(market["tokenIds"][0])
    assert 0 <= float(mid["mid"]) <= 1


async def test_price_history(data, gamma):
    market = await _pick_market(gamma)
    envelope = await data.get_price_history(token_id=market["tokenIds"][0], interval="1d")
    assert isinstance(envelope["data"], list)
    if envelope["data"]:
        point = envelope["data"][0]
        assert "price" in point and "timestamp" in point


async def test_holders(data, gamma):
    market = await _pick_market(gamma)
    envelope = await data.get_holders(condition_id=market["conditionId"], limit=5)
    assert isinstance(envelope["data"], list)


async def test_leaderboard(data):
    envelope = await data.get_leaderboard(time_period="day", sort_by="PNL", limit=5)
    assert isinstance(envelope["data"], list)


async def test_user_chain_via_leaderboard(data):
    """Discover an address from the leaderboard, then exercise user endpoints."""
    envelope = await data.get_leaderboard(time_period="day", sort_by="PNL", limit=10)
    rows = envelope["data"]
    address = next(
        (row.get("user_id") for row in rows if str(row.get("user_id", "")).startswith("0x")),
        None,
    )
    if not address:
        pytest.skip("leaderboard returned no 0x user_id to chain into user endpoints")
    positions = await data.get_positions(user=address, limit=5)
    assert isinstance(positions["data"], list)
    value = await data.get_value(user=address)
    assert "value" in value or "proxy_wallet" in value
