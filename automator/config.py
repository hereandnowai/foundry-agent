import json
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_json(name: str) -> dict:
    path = ROOT / name
    if not path.exists():
        raise FileNotFoundError(
            f"{name} not found in {ROOT}. Copy it from the template and fill in real values."
        )
    return json.loads(path.read_text())


@dataclass
class UpgradCredentials:
    url: str
    username: str
    password: str


@dataclass
class AzureCredentials:
    login_url: str
    username: str
    password: str


COURSE_NAME = "Azure Agentic AI"


@dataclass
class ResourceTarget:
    # Names must be globally/regionally unique in Azure, so main.py appends a
    # random suffix at run time rather than reusing these verbatim.
    resource_group_prefix: str = "rg-foundry-agent"
    project_prefix: str = "foundry-proj"
    foundry_resource_prefix: str = "aif"
    region: str = "eastus2"
    chat_model: str = "gpt-4o"          # override to whatever is actually in the model catalog
    chat_model_version: str = "2024-11-20"
    embedding_model: str = "text-embedding-3-large"
    embedding_model_version: str = "1"


def load_upgrad_credentials() -> UpgradCredentials:
    data = _load_json("credentials.json")
    return UpgradCredentials(url=data["url"], username=data["username"], password=data["password"])


def load_azure_credentials() -> AzureCredentials:
    data = _load_json("azure_credentials.json")
    return AzureCredentials(
        login_url=data["login_url"], username=data["username"], password=data["password"]
    )


ENV_PATH = ROOT / ".env"
