from playwright.async_api import Page
from semantic_kernel import Kernel

from automator.browser_plugin import LabAutomationPlugin


def build_kernel(page: Page) -> tuple[Kernel, LabAutomationPlugin]:
    """Wire the browser plugin into a Semantic Kernel instance.

    No LLM connector is registered by default: every step in this flow is a
    fixed, known sequence, so a planner would add latency/cost without
    adding value. Add an AzureChatCompletion/OpenAIChatCompletion service
    here and swap main.py's fixed call sequence for kernel.invoke_prompt(...)
    with an SK planner if you want the agent to reason about ordering
    dynamically (e.g. to recover from unexpected pages).
    """
    kernel = Kernel()
    plugin = LabAutomationPlugin(page)
    kernel.add_plugin(plugin, plugin_name="LabAutomation")
    return kernel, plugin
