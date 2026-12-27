"""CLI driver: each invocation connects to the persistent browser server,
performs ONE action against the current page, optionally screenshots, then
exits without closing the browser (state persists server-side).

Usage examples:
  uv run python -m automator.devtools.step new_page
  uv run python -m automator.devtools.step goto https://example.com
  uv run python -m automator.devtools.step fill --placeholder Username --value foo
  uv run python -m automator.devtools.step click --role button --name "Log in"
  uv run python -m automator.devtools.step screenshot out.png
  uv run python -m automator.devtools.step dump
  uv run python -m automator.devtools.step use_latest_page
"""
import argparse
import asyncio
import json
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent.parent
CDP_PORT_FILE = ROOT / "run_state" / "cdp_port.txt"
PAGE_INDEX_FILE = ROOT / "run_state" / "page_index.txt"


def _get_page_index() -> int:
    if PAGE_INDEX_FILE.exists():
        return int(PAGE_INDEX_FILE.read_text().strip() or 0)
    return 0


def _set_page_index(i: int) -> None:
    PAGE_INDEX_FILE.write_text(str(i))


async def _get_page(browser):
    contexts = browser.contexts
    if not contexts:
        context = await browser.new_context()
    else:
        context = contexts[0]

    if not context.pages:
        page = await context.new_page()
    else:
        idx = min(_get_page_index(), len(context.pages) - 1)
        page = context.pages[idx]
    return context, page


async def run(args) -> None:
    port = CDP_PORT_FILE.read_text().strip()
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(f"http://localhost:{port}")
        context, page = await _get_page(browser)
        if args.cmd not in ("new_page", "use_latest_page", "list_pages"):
            await page.bring_to_front()

        if args.cmd == "new_page":
            page = await context.new_page()
            _set_page_index(len(context.pages) - 1)
            print(f"new page index {len(context.pages) - 1}")

        elif args.cmd == "use_latest_page":
            _set_page_index(len(context.pages) - 1)
            print(f"using page index {len(context.pages) - 1}, url={context.pages[-1].url}")

        elif args.cmd == "list_pages":
            for i, pg in enumerate(context.pages):
                print(i, pg.url)

        elif args.cmd == "goto":
            await page.goto(args.url, wait_until="domcontentloaded")
            await page.wait_for_timeout(1500)
            print(f"url now: {page.url}")

        elif args.cmd == "fill":
            locator = _resolve_locator(page, args)
            await locator.fill(args.value)
            print("filled")

        elif args.cmd == "click":
            locator = _resolve_locator(page, args)
            await locator.click(timeout=args.timeout)
            await page.wait_for_timeout(1200)
            print(f"clicked, url now: {page.url}")

        elif args.cmd == "press":
            await page.keyboard.press(args.key)
            print("pressed")

        elif args.cmd == "wait":
            locator = _resolve_locator(page, args)
            await locator.wait_for(timeout=args.timeout)
            print("appeared")

        elif args.cmd == "screenshot":
            await page.bring_to_front()
            await page.wait_for_timeout(300)
            await page.screenshot(
                path=args.path, full_page=False, timeout=10_000, animations="disabled"
            )
            print(f"saved {args.path}")

        elif args.cmd == "dump":
            print(json.dumps({"url": page.url, "title": await page.title()}))

        elif args.cmd == "text_content":
            locator = _resolve_locator(page, args)
            print(await locator.text_content())

        elif args.cmd == "input_value":
            locator = _resolve_locator(page, args)
            print(await locator.input_value())

        elif args.cmd == "js_click":
            locator = _resolve_locator(page, args)
            await locator.evaluate("el => el.click()")
            print("js-clicked")

        elif args.cmd == "count":
            locator = _resolve_locator(page, args)
            print(await locator.count())

        else:
            raise SystemExit(f"unknown cmd {args.cmd}")


def _resolve_locator(page, args):
    if args.role:
        loc = page.get_by_role(args.role, name=args.name) if args.name else page.get_by_role(args.role)
    elif args.placeholder:
        loc = page.get_by_placeholder(args.placeholder)
    elif args.text:
        loc = page.get_by_text(args.text)
    elif args.selector:
        loc = page.locator(args.selector)
    else:
        raise SystemExit("must pass one of --role/--placeholder/--text/--selector")
    if args.nth is not None:
        loc = loc.nth(args.nth)
    return loc


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("cmd")
    parser.add_argument("url", nargs="?")
    parser.add_argument("path", nargs="?")
    parser.add_argument("--role")
    parser.add_argument("--name")
    parser.add_argument("--placeholder")
    parser.add_argument("--text")
    parser.add_argument("--selector")
    parser.add_argument("--value")
    parser.add_argument("--key")
    parser.add_argument("--nth", type=int, default=None)
    parser.add_argument("--timeout", type=int, default=15_000)
    args = parser.parse_args()

    if args.cmd == "screenshot" and not args.path:
        args.path = args.url  # positional shift
    if args.cmd == "goto" and args.url is None:
        raise SystemExit("goto requires a url")

    asyncio.run(run(args))


if __name__ == "__main__":
    main()
