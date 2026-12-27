"""
End-to-end runner:
  upGrad login -> Azure Lab -> Continue/Start Lab -> Open Console
  -> Azure sign-in -> create Foundry resource/project
  -> deploy chat + embedding models -> pull key/endpoint -> update .env

Run with:  python -m automator.main
Requires:  pip install -r requirements.txt && playwright install chromium
Needs credentials.json and azure_credentials.json filled in at repo root
(see automator/config.py for the expected shape).
"""
import asyncio
import secrets

from playwright.async_api import async_playwright

from automator.config import ResourceTarget, load_azure_credentials, load_upgrad_credentials
from automator.env_writer import update_env
from automator.kernel_setup import build_kernel


async def run() -> None:
    upgrad_creds = load_upgrad_credentials()
    azure_creds = load_azure_credentials()
    target = ResourceTarget()
    unique_suffix = secrets.token_hex(3)  # e.g. "a1b2c3" - keeps names globally unique

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False, slow_mo=150)
        context = await browser.new_context()
        page = await context.new_page()

        kernel, plugin = build_kernel(page)

        print("-> Logging into upGrad...")
        await plugin.login_upgrad(upgrad_creds)

        print("-> Opening Azure Lab console...")
        await plugin.open_lab_console()

        print("-> Signing into Azure...")
        await plugin.login_azure(azure_creds)

        print("-> Creating Foundry resource + project (assisted)...")
        resource_info = await plugin.create_foundry_resource(target, unique_suffix)

        print("-> Deploying chat + embedding models (assisted)...")
        await plugin.deploy_models(target, resource_info["project_name"])

        print("-> Extracting API key + endpoint...")
        creds = await plugin.extract_credentials(resource_info["foundry_name"])

        update_env(
            {
                "AZURE_OPENAI_API_KEY": creds["api_key"],
                "AZURE_OPENAI_ENDPOINT": creds["endpoint"],
                "AZURE_OPENAI_MODEL": target.chat_model,
                "AZURE_OPENAI_EMBEDDING_MODEL": target.embedding_model,
            }
        )
        print(f"-> .env updated. Resource group: {resource_info['resource_group']}")

        await browser.close()


if __name__ == "__main__":
    asyncio.run(run())
