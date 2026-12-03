"""Entry point: ``polymarket-mcp`` or ``python -m polymarket_mcp``.

Default transport is stdio (what MCP clients launch). ``--http`` serves the
MCP Streamable HTTP transport on a local port instead, so clients can connect
to ``http://<host>:<port>/mcp`` and anything can probe ``/health``.
"""

import argparse

from .server import server

DEFAULT_HTTP_HOST = "127.0.0.1"
DEFAULT_HTTP_PORT = 8787


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="polymarket-mcp",
        description="Read-only Polymarket MCP server (stdio by default, or Streamable HTTP with --http).",
    )
    parser.add_argument(
        "--http",
        action="store_true",
        help="serve MCP over Streamable HTTP instead of stdio",
    )
    parser.add_argument(
        "--host",
        default=DEFAULT_HTTP_HOST,
        help=f"HTTP bind host (default {DEFAULT_HTTP_HOST})",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_HTTP_PORT,
        help=f"HTTP bind port (default {DEFAULT_HTTP_PORT})",
    )
    args = parser.parse_args()

    if args.http:
        import uvicorn

        # stateless_http=True: no session handshake state on the server side,
        # so any HTTP client can POST initialize + calls independently.
        app = server.streamable_http_app(stateless_http=True, json_response=True)
        uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    else:
        server.run(transport="stdio")


if __name__ == "__main__":
    main()
