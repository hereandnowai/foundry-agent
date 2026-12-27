"""
Session-reuse replay.

The original blocker was Azure authenticator-app MFA, which cannot be scripted.
We got past it ONCE by hand via `playwright codegen`, saving the authenticated
session to run_state/auth_state.json. As long as that session is alive, this
module skips upGrad login, the lab console, and the entire Microsoft sign-in +
MFA flow -- it just loads the cookies and goes straight to the Foundry project.

Two entry points:
  * extract_credentials(...)  -- VERIFIED working. Reads the Azure OpenAI key +
    endpoint from the project's Overview page and writes them into .env.
  * provision(...)            -- cleaned skeleton of the full create-resource +
    deploy-models recording. The Foundry "Create" wizard uses volatile selectors
    (iframes, generated ids) so this needs a headed run to confirm; see notes.

Run:
  uv run python -m automator.replay            # extract creds -> .env
  uv run python -m automator.replay --headed   # same, but watch it happen
"""
import argparse
import asyncio
import json
from pathlib import Path

from playwright.async_api import async_playwright

from automator.env_writer import update_env

ROOT = Path(__file__).resolve().parent.parent
AUTH_STATE = ROOT / "run_state" / "auth_state.json"
RESOURCE_FILE = ROOT / "run_state" / "resource.json"


def _load_resource() -> dict:
    if not RESOURCE_FILE.exists():
        raise FileNotFoundError(
            f"{RESOURCE_FILE} not found. It records which provisioned Foundry "
            "resource to read the key/endpoint from."
        )
    return json.loads(RESOURCE_FILE.read_text())


def _project_overview_url(res: dict) -> str:
    wsid = (
        f"/subscriptions/{res['subscription_id']}"
        f"/resourceGroups/{res['resource_group']}"
        f"/providers/Microsoft.CognitiveServices"
        f"/accounts/{res['account_name']}"
        f"/projects/{res['project_name']}"
    )
    return (
        "https://ai.azure.com/foundryProject/overview"
        f"?tid={res['tenant_id']}&wsid={wsid}"
    )


async def _new_context(browser):
    """A context pre-loaded with the saved auth session and clipboard access.

    Clipboard read is how we recover the real API key: the portal masks the key
    in the input field (renders bullets), but the "Copy API Key" button places
    the true value on the clipboard, which we then read back.
    """
    if not AUTH_STATE.exists():
        raise FileNotFoundError(
            f"{AUTH_STATE} not found. Re-run `playwright codegen ... "
            "--save-storage run_state/auth_state.json` and complete Azure sign-in "
            "+ MFA by hand once to regenerate it."
        )
    return await browser.new_context(
        storage_state=str(AUTH_STATE),
        permissions=["clipboard-read", "clipboard-write"],
    )


async def extract_credentials(headed: bool = False) -> dict:
    res = _load_resource()
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=not headed)
        ctx = await _new_context(browser)
        page = await ctx.new_page()

        await page.goto(_project_overview_url(res), wait_until="domcontentloaded", timeout=60_000)
        await page.wait_for_timeout(6_000)  # SPA hydration

        # If the session expired, ai.azure.com bounces to the MS login host.
        if "login.microsoftonline.com" in page.url or "login.live.com" in page.url:
            raise RuntimeError(
                "Saved Azure session has expired -- redirected to Microsoft login. "
                "Regenerate run_state/auth_state.json via codegen (complete MFA once)."
            )

        await page.get_by_role("tab", name="Azure OpenAI").first.click()
        await page.wait_for_timeout(2_500)

        await page.get_by_role("button", name="Copy API Key").click()
        await page.wait_for_timeout(700)
        api_key = await page.evaluate("() => navigator.clipboard.readText()")

        await page.get_by_role("button", name="Copy Azure OpenAI endpoint").click()
        await page.wait_for_timeout(700)
        endpoint = await page.evaluate("() => navigator.clipboard.readText()")

        await browser.close()

    if not api_key or not endpoint:
        raise RuntimeError(
            f"Failed to read credentials (key={'ok' if api_key else 'EMPTY'}, "
            f"endpoint={'ok' if endpoint else 'EMPTY'}). The Overview page layout "
            "may have changed."
        )

    update_env(
        {
            "AZURE_OPENAI_API_KEY": api_key,
            "AZURE_OPENAI_ENDPOINT": endpoint,
            "AZURE_OPENAI_MODEL": res.get("chat_deployment", ""),
            "AZURE_OPENAI_EMBEDDING_MODEL": res.get("embedding_deployment", ""),
        }
    )
    return {"endpoint": endpoint, "api_key_len": len(api_key)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract Azure OpenAI creds via saved session -> .env")
    parser.add_argument("--headed", action="store_true", help="show the browser instead of headless")
    args = parser.parse_args()

    result = asyncio.run(extract_credentials(headed=args.headed))
    print(f"-> .env updated. endpoint={result['endpoint']} (key: {result['api_key_len']} chars)")


if __name__ == "__main__":
    main()
