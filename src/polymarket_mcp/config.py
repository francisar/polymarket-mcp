"""Runtime configuration: API base URLs, timeouts, and paging defaults.

Everything is overridable through environment variables; with none set the
server works against Polymarket production, key-free and read-only.
"""

import os

# Public read-only APIs. No credentials are needed for any of them.
GAMMA_API_BASE = os.environ.get(
    "POLYMARKET_GAMMA_API_URL", "https://gamma-api.polymarket.com"
)
CLOB_API_BASE = os.environ.get(
    "POLYMARKET_CLOB_API_URL", "https://clob.polymarket.com"
)
DATA_API_BASE = os.environ.get(
    "POLYMARKET_DATA_API_URL", "https://data-api.polymarket.com"
)

USER_AGENT = "polymarket-mcp/0.1.0 (read-only; +https://github.com/polymarket)"

REQUEST_TIMEOUT_SECONDS = float(os.environ.get("POLYMARKET_HTTP_TIMEOUT", "15"))
MAX_RETRIES_ON_429 = 2

# Tool-level paging defaults. Defaults are conservative to protect the caller's
# context window; callers can raise `limit` up to MAX_LIMIT.
DEFAULT_LIMIT = 20
MAX_LIMIT = 100
