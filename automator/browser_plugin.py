"""
Playwright-backed browser actions, exposed as Semantic Kernel functions so an
SK agent/planner can call them by name. The upGrad -> lab console steps are
stable enough to script blindly. Azure sign-in and the Foundry creation
wizard are not: Microsoft login can require MFA, and the Foundry
resource/project/model-deployment wizard is a multi-step dynamic React app
that changes frequently. For those steps this plugin drives what it safely
can and pauses for a human at points where guessing a selector would be
worse than asking.
"""
import asyncio

from playwright.async_api import Page, TimeoutError as PWTimeoutError
from semantic_kernel.functions import kernel_function

from automator.config import COURSE_NAME, AzureCredentials, ResourceTarget, UpgradCredentials


def _pause(message: str) -> None:
    input(f"\n[ACTION NEEDED] {message}\nPress Enter here once done...\n")


class LabAutomationPlugin:
    def __init__(self, page: Page):
        self.page = page

    # ---------- upGrad lab ----------

    @kernel_function(description="Log into upGrad labs with the stored username/password")
    async def login_upgrad(self, creds: UpgradCredentials) -> str:
        page = self.page
        # Moodle's login form sets its session/login token via JS after the
        # initial HTML loads; submitting before that settles gets rejected
        # with a "Your session has timed out" bounce back to this same page,
        # so wait for the network to go quiet (not just domcontentloaded)
        # before touching the form.
        await page.goto(creds.url, wait_until="networkidle")

        username_field = page.get_by_placeholder("Username").or_(page.locator("input[name='username']"))
        password_field = page.get_by_placeholder("Password").or_(page.locator("input[name='password']"))
        await username_field.wait_for(state="visible", timeout=15_000)

        await username_field.fill(creds.username)
        await password_field.fill(creds.password)
        await page.get_by_role("button", name="Log in").or_(
            page.locator("button[type='submit']")
        ).click()
        await page.wait_for_load_state("networkidle")

        if await page.get_by_text("session has timed out").count():
            # One retry: reload the fresh login page (new token) and submit
            # again, since the first attempt can still lose the race above.
            await page.goto(creds.url, wait_until="networkidle")
            await username_field.wait_for(state="visible", timeout=15_000)
            await username_field.fill(creds.username)
            await password_field.fill(creds.password)
            await page.get_by_role("button", name="Log in").or_(
                page.locator("button[type='submit']")
            ).click()
            await page.wait_for_load_state("networkidle")

        return "upGrad login submitted"

    @kernel_function(description="Navigate My Courses -> Azure Agentic AI -> Azure Lab -> Continue Lab -> Start Lab -> Open Console")
    async def open_lab_console(self) -> str:
        page = self.page

        # Login sometimes lands on the course page directly, sometimes on the
        # /my/ dashboard with a "recently accessed courses" tile instead - so
        # only click into the course if the Azure Lab link isn't visible yet.
        azure_lab_link = page.get_by_role("link", name="Azure Lab").first
        try:
            await azure_lab_link.wait_for(timeout=5_000)
        except PWTimeoutError:
            await page.get_by_role("link", name=COURSE_NAME).first.click()
            await page.wait_for_load_state("networkidle")
            await azure_lab_link.wait_for(timeout=15_000)

        await azure_lab_link.click()
        await page.wait_for_load_state("networkidle")

        continue_btn = page.get_by_role("button", name="Continue Lab")
        if await continue_btn.count():
            await continue_btn.click()
            await page.wait_for_load_state("networkidle")

        # "Start Lab" spins up the sandbox VM/subscription; it can take a
        # couple minutes, and the click doesn't always register on the first
        # try (React re-renders the button), so poll rather than click-once.
        open_console_btn = page.get_by_role("button", name="Open Console")
        start_btn = page.get_by_role("button", name="Start Lab")
        deadline = asyncio.get_event_loop().time() + 240
        while asyncio.get_event_loop().time() < deadline:
            if await open_console_btn.count():
                break
            if await start_btn.count():
                try:
                    await start_btn.click(timeout=3_000)
                except PWTimeoutError:
                    pass  # likely disabled/mid-transition; re-check next loop
            await page.wait_for_timeout(5_000)
        await open_console_btn.wait_for(timeout=30_000)

        async with page.context.expect_page() as new_page_info:
            await open_console_btn.click()
        console_page = await new_page_info.value
        await console_page.wait_for_load_state("domcontentloaded")
        self.page = console_page
        return "Console opened"

    # ---------- Azure sign-in ----------

    @kernel_function(description="Sign into Azure Portal (portal.azure.com) with the sandbox org account")
    async def login_azure(self, creds: AzureCredentials) -> str:
        page = self.page
        await page.goto("https://portal.azure.com", wait_until="domcontentloaded")

        await page.locator("input[type='email']").fill(creds.username)
        await page.get_by_role("button", name="Next").click()

        await page.locator("input[type='password']").wait_for(timeout=30_000)
        await page.locator("input[type='password']").fill(creds.password)
        await page.get_by_role("button", name="Sign in").click()

        # MFA / "Stay signed in?" prompts are account-specific and can't be
        # scripted blindly. Give the human a chance to clear them.
        try:
            stay_signed_in = page.get_by_role("button", name="Yes")
            await stay_signed_in.wait_for(timeout=15_000)
            await stay_signed_in.click()
        except PWTimeoutError:
            pass

        try:
            await page.wait_for_url("**/portal.azure.com/**", timeout=20_000)
        except PWTimeoutError:
            _pause(
                "Complete Azure sign-in manually in the opened browser window "
                "(MFA / 'stay signed in' / consent screens), then continue."
            )
        return "Azure portal signed in"

    # ---------- Foundry resource + models ----------

    @kernel_function(description="Create an Azure AI Foundry resource + project with unique generated names")
    async def create_foundry_resource(self, target: ResourceTarget, unique_suffix: str) -> dict:
        page = self.page
        resource_group = f"{target.resource_group_prefix}-{unique_suffix}"
        foundry_name = f"{target.foundry_resource_prefix}-{unique_suffix}"
        project_name = f"{target.project_prefix}-{unique_suffix}"

        await page.goto(
            "https://portal.azure.com/#create/Microsoft.CognitiveServicesAIFoundry",
            wait_until="domcontentloaded",
        )

        _pause(
            "The Foundry 'Create resource' wizard is a multi-page dynamic form "
            "(subscription, resource group, region, name, network, tags) that "
            "changes across Azure releases, so it isn't scripted blindly here.\n"
            f"Please fill it in with:\n"
            f"  Resource group : {resource_group}  (create new)\n"
            f"  Region         : {target.region}\n"
            f"  Foundry name   : {foundry_name}\n"
            f"  Project name   : {project_name}\n"
            "Click Review + Create -> Create, and wait for deployment to finish."
        )

        return {
            "resource_group": resource_group,
            "foundry_name": foundry_name,
            "project_name": project_name,
        }

    @kernel_function(description="Deploy the chat + embedding models in the Foundry model catalog")
    async def deploy_models(self, target: ResourceTarget, project_name: str) -> str:
        _pause(
            "In the Azure AI Foundry portal (ai.azure.com), open the project "
            f"'{project_name}' -> Model catalog, and deploy:\n"
            f"  Chat model      : {target.chat_model} (version {target.chat_model_version})\n"
            f"  Embedding model : {target.embedding_model} (version {target.embedding_model_version})\n"
            "Wait until both deployments show status 'Succeeded'."
        )
        return "Models deployed"

    @kernel_function(description="Read the API key and endpoint from the Foundry resource's Keys and Endpoint page")
    async def extract_credentials(self, foundry_name: str) -> dict:
        page = self.page
        await page.goto(
            f"https://portal.azure.com/#view/Microsoft_Azure_ProjectOxford/CognitiveServicesHubBlade/"
            f"~/Keys/resourceName/{foundry_name}",
            wait_until="domcontentloaded",
        )

        try:
            await page.get_by_text("KEY 1").wait_for(timeout=15_000)
        except PWTimeoutError:
            _pause(
                f"Open the '{foundry_name}' resource -> Resource Management -> Keys and Endpoint "
                "blade manually, then continue."
            )

        show_key = page.get_by_role("button", name="Show Keys")
        if await show_key.count():
            await show_key.click()

        endpoint = await page.locator("input[id*='endpoint' i]").first.input_value()
        api_key = await page.locator("input[id*='key1' i]").first.input_value()

        if not endpoint or not api_key:
            _pause(
                "Could not read the endpoint/key fields automatically (the portal's "
                "DOM ids vary by release). Copy them manually when prompted next."
            )
            endpoint = endpoint or input("Paste AZURE_OPENAI_ENDPOINT: ").strip()
            api_key = api_key or input("Paste AZURE_OPENAI_API_KEY: ").strip()

        return {"endpoint": endpoint, "api_key": api_key}
