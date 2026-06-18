"""CLI entry point for browser-bridge."""

import argparse
import asyncio
import sys

from browser_bridge.cdp import CDPConnection
from browser_bridge.mcp_server import main as mcp_main


def cmd_status(args):
    async def run():
        conn = CDPConnection(cdp_url=args.cdp_url)
        try:
            await conn.connect()
            tabs = await conn.list_tabs()
            print(f"Connected: {conn.is_connected}")
            print(f"CDP URL: {conn._cdp_url}")
            print(f"Tabs: {len(tabs)}")
            for t in tabs:
                print(f"  {t.target_id}  {t.title[:60]}  {t.url[:80]}")
        except Exception as e:
            print(f"Error: {e}", file=sys.stderr)
            sys.exit(1)
        finally:
            await conn.disconnect()
    asyncio.run(run())


def cmd_nav(args):
    async def run():
        conn = CDPConnection(cdp_url=args.cdp_url)
        try:
            await conn.connect()
            url = await conn.navigate(args.url)
            print(f"Navigated to: {url}")
        finally:
            await conn.disconnect()
    asyncio.run(run())


def cmd_shot(args):
    async def run():
        conn = CDPConnection(cdp_url=args.cdp_url)
        try:
            await conn.connect()
            data, mime = await conn.screenshot(full_page=args.full)
            path = args.output or "screenshot.png"
            with open(path, "wb") as f:
                f.write(data)
            print(f"Screenshot saved: {path} ({len(data)} bytes, {mime})")
        finally:
            await conn.disconnect()
    asyncio.run(run())


def cmd_mcp(args):
    mcp_main()


def main():
    parser = argparse.ArgumentParser(description="browser-bridge: Agent-agnostic browser control")
    sub = parser.add_subparsers(dest="command")

    p_mcp = sub.add_parser("mcp", help="Run MCP server (stdio)")
    p_mcp.set_defaults(func=cmd_mcp)

    p_status = sub.add_parser("status", help="Check bridge status")
    p_status.add_argument("--cdp-url", help="Chrome CDP URL (default: auto-discover)")
    p_status.set_defaults(func=cmd_status)

    p_nav = sub.add_parser("nav", help="Navigate to URL")
    p_nav.add_argument("url")
    p_nav.add_argument("--cdp-url")
    p_nav.set_defaults(func=cmd_nav)

    p_shot = sub.add_parser("shot", help="Take screenshot")
    p_shot.add_argument("--output", "-o", help="Output file (default: screenshot.png)")
    p_shot.add_argument("--full", action="store_true", help="Full page")
    p_shot.add_argument("--cdp-url")
    p_shot.set_defaults(func=cmd_shot)

    args = parser.parse_args()
    if hasattr(args, "func"):
        args.func(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
