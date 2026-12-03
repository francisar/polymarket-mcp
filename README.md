# Polymarket MCP Server (read-only)

A Model Context Protocol (MCP) server exposing **read-only** Polymarket data:
market discovery, live prices, order books, price history, user positions,
trades, activity, holders, and leaderboards.

No API keys, no private keys, no configuration — every tool hits Polymarket's
public read-only endpoints. Trading (order placement, cancellation, on-chain
operations) is intentionally out of scope; the client layer is structured so it
can be added later without touching the tool definitions.

## Run

```bash
scripts/serve.sh               # HTTP mode (foreground): http://127.0.0.1:8787/mcp
scripts/serve.sh --stdio       # stdio mode (what MCP clients spawn)
POLYMARKET_HTTP_PORT=8788 scripts/serve.sh   # custom port

# or directly:
uv run polymarket-mcp          # stdio MCP server (what MCP clients launch)
uv run polymarket-mcp --http   # Streamable HTTP on http://127.0.0.1:8787/mcp
```

### HTTP mode

```bash
uv run polymarket-mcp --http --host 127.0.0.1 --port 8787
```

- MCP endpoint: `http://127.0.0.1:8787/mcp` (Streamable HTTP, stateless, JSON responses)
- Health check: `curl http://127.0.0.1:8787/health`
- Point any MCP client's `http`-type server config at the `/mcp` URL.

### Autostart & auto-restart on macOS (launchd)

`scripts/install_launchd.sh` registers the server as a macOS LaunchAgent:
it starts at login (`RunAtLoad`) and launchd restarts it automatically if it
crashes (`KeepAlive`, 5s throttle). Logs land in `logs/`.

```bash
scripts/install_launchd.sh     # install (idempotent; also refreshes config)
launchctl list | grep polymarket     # status (first column = PID)
scripts/uninstall_launchd.sh   # stop and remove
```

Port/host can be overridden when installing: `POLYMARKET_HTTP_PORT=9000 scripts/install_launchd.sh`.

On Linux, use a systemd user unit (`Restart=always`, `WantedBy=default.target`)
with the same `.venv/bin/polymarket-mcp --http ...` command line.

### Install from git (for users of this repo)

```bash
uvx --from git+https://github.com/<you>/polymarket-mcp polymarket-mcp --http
```

Any MCP client that speaks stdio can launch it, e.g.:

```json
{
  "mcpServers": {
    "polymarket": {
      "type": "stdio",
      "command": "uv",
      "args": ["run", "--directory", "/path/to/polymarket-mcp", "polymarket-mcp"]
    }
  }
}
```

## Tools (16, all read-only)

### Discovery — Gamma API (`gamma-api.polymarket.com`)

| Tool | Purpose |
|---|---|
| `search_markets` | Free-text search across events/tags/profiles |
| `list_markets` | Filter/sort markets (volume, liquidity, tag, active/closed) |
| `get_market` | One market by numeric id **or slug**; returns `conditionId` + `tokenIds` |
| `list_events` | Filter/sort events (markets nested) |
| `get_event` | One event by id **or slug** |
| `list_tags` | Category tags (usable as `tag_id`) |

### Market data — CLOB API (`clob.polymarket.com`)

| Tool | Purpose |
|---|---|
| `get_order_book` | Full book + computed best bid/ask/spread |
| `get_price` | Best ask (`side=BUY`) or best bid (`side=SELL`) |
| `get_midpoint` | Mid of the book |

### Users & history — Data API v2 (`data-api.polymarket.com/v2`)

| Tool | Purpose |
|---|---|
| `get_price_history` | Price series (`interval` or ≤15-day `start`/`end`, `bucket_seconds`) |
| `get_positions` | User positions (OPEN / REDEEMABLE / CLOSED …) |
| `get_user_trades` | Trade history by user and/or market |
| `get_user_activity` | Activity feed (TRADE / SPLIT / MERGE / REDEEM …) |
| `get_holders` | Top holders for a market condition id |
| `get_portfolio_value` | User portfolio value marked to market |
| `get_leaderboard` | Trader rankings by PnL/volume (day/week/month/all) |

### Conventions

- **`token_id` for CLOB tools** comes from `get_market`/`list_markets` → `tokenIds`
  (index-aligned with `outcomes`; index 0 = YES). It is **not** a slug or condition id.
- **`user` for Data API tools** is the Polymarket profile wallet address
  (the proxy wallet shown on polymarket.com, `0x...`).
- `limit` defaults to 20, capped at 100, to protect the caller's context.
- Cursor-based tools return `has_more` / `next_cursor`; pass `next_cursor`
  back as `cursor` for the next page (Data API v2 rejects `offset`).

## Configuration (optional, env)

| Variable | Default |
|---|---|
| `POLYMARKET_GAMMA_API_URL` | `https://gamma-api.polymarket.com` |
| `POLYMARKET_CLOB_API_URL` | `https://clob.polymarket.com` |
| `POLYMARKET_DATA_API_URL` | `https://data-api.polymarket.com` |
| `POLYMARKET_HTTP_TIMEOUT` | `15` (seconds) |

## Layout

```
src/polymarket_mcp/
├── __main__.py    # entry point: stdio by default, --http for Streamable HTTP
├── server.py      # MCPServer app + 16 tool definitions (+ /health route)
├── config.py      # base URLs / timeouts (env-overridable)
├── http.py        # shared AsyncClient, 429 backoff, model-readable errors
├── normalize.py   # Gamma JSON-encoded-string field parsing (outcomes/prices/token ids)
└── clients/
    ├── gamma.py     # /markets /events /public-search /tags
    ├── clob.py      # /book /price /midpoint
    └── data_api.py  # /v2/positions /trades /activity /holders /value /leaderboard /prices-history

scripts/
├── serve.sh               # foreground launcher (HTTP or --stdio)
├── install_launchd.sh     # macOS LaunchAgent: autostart + crash restart
├── uninstall_launchd.sh   # remove the LaunchAgent
└── e2e_stdio_check.py     # full stdio handshake: initialize → tools/list → tools/call
```

## Tests

```bash
uv run pytest          # live-API smoke tests (read-only, hits production APIs)
uv run python scripts/e2e_stdio_check.py   # full stdio handshake: initialize → tools/list → tools/call
```

## License

MIT — see [LICENSE](LICENSE). Not affiliated with Polymarket.

