"""End-to-end stdio check: initialize -> tools/list -> tools/call over the real MCP protocol.

Run with: uv run python scripts/e2e_stdio_check.py
Spawns this project's server as a subprocess (same way an MCP client would).
"""

import asyncio
import json
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

EXPECTED_TOOLS = {
    "search_markets",
    "list_markets",
    "get_market",
    "list_events",
    "get_event",
    "list_tags",
    "get_order_book",
    "get_price",
    "get_midpoint",
    "get_price_history",
    "get_positions",
    "get_user_trades",
    "get_user_activity",
    "get_holders",
    "get_portfolio_value",
    "get_leaderboard",
}


async def main() -> int:
    params = StdioServerParameters(command=sys.executable, args=["-m", "polymarket_mcp"])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            names = {t.name for t in tools.tools}
            missing = EXPECTED_TOOLS - names
            if missing:
                print(f"FAIL: missing tools: {sorted(missing)} (advertised: {sorted(names)})")
                return 1
            print(f"tools/list -> {len(names)} tools, all 16 expected present")

            markets = json.loads(
                (await session.call_tool("list_markets", {"limit": 3})).content[0].text
            )
            market = next(m for m in markets if m.get("tokenIds"))
            token_id = market["tokenIds"][0]
            print(f"using token_id={token_id[:16]}... from: {market['question'][:60]}")

            checks = [
                ("get_order_book", {"token_id": token_id}),
                ("get_price", {"token_id": token_id, "side": "BUY"}),
                ("get_midpoint", {"token_id": token_id}),
                ("get_price_history", {"token_id": token_id, "interval": "1d"}),
                ("search_markets", {"q": "bitcoin"}),
                ("get_leaderboard", {"time_period": "day", "limit": 3}),
            ]
            for name, args in checks:
                result = await session.call_tool(name, args)
                if result.is_error:
                    print(f"FAIL {name}: {result.content[0].text[:200]}")
                    return 1
                preview = result.content[0].text[:100].replace("\n", " ")
                print(f"ok {name}: {preview}...")

            # An invalid argument must come back as a readable tool error, not a crash.
            result = await session.call_tool("get_price_history", {"token_id": token_id})
            if not result.is_error:
                print("FAIL: get_price_history without interval/start-end should be a tool error")
                return 1
            print(f"ok error-path: {result.content[0].text[:100]}")

            print("E2E OK")
            return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
