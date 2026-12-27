"""
Start the upGrad Azure sandbox for this session so its subscription attaches
to the AAD identity in azure_credentials.json. This must run (and the "Open
Console" popup must finish loading) BEFORE `az login` / automator.provision,
otherwise `az login` reports "No subscriptions found" even with a valid MFA
sign-in - the subscription simply hasn't been provisioned yet.

Only drives the upGrad dashboard -> Azure Lab -> Continue/Start Lab -> Open
Console steps (stable, scripted blindly). It deliberately stops there and
does not attempt the Azure portal sign-in or Foundry resource wizard inside
the popup - `az login` + `automator.provision` handle everything past this
point more reliably.

Run with:
    uv run python -m automator.start_lab
"""
import asyncio

from playwright.async_api import async_playwright

from automator.config import ROOT, load_upgrad_credentials
from automator.kernel_setup import build_kernel


async def run() -> None:
    upgrad_creds = load_upgrad_credentials()

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False, slow_mo=150)
        context = await browser.new_context()
        page = await context.new_page()

        _, plugin = build_kernel(page)

        print("-> Logging into upGrad labs...")
        await plugin.login_upgrad(upgrad_creds)

        print("-> Starting Azure Lab (this can take a couple minutes to provision)...")
        try:
            await plugin.open_lab_console()
        except Exception:
            await page.screenshot(path="run_state/start_lab_fail.png", full_page=True)
            (ROOT / "run_state" / "start_lab_fail.html").write_text(await page.content())
            print(f"-> FAILED. Current URL: {page.url}")
            print("   Dumped run_state/start_lab_fail.png and .html for inspection.")
            raise

        print("-> Lab console opened. Subscription should now be attached.")
        print("   Leave this browser window open, then run:")
        print("     az login --tenant 347d1228-8668-4cf4-bf10-bb7b3abf9ccc")
        print("     uv run python -m automator.provision")

        await browser.close()


if __name__ == "__main__":
    asyncio.run(run())
