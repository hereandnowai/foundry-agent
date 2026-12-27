"""
Provision a fresh Azure AI Foundry (AIServices) resource + model deployments via
the Azure CLI, then write the connection details into .env.

Prereq (once per lab session, ~8h):
    az login --tenant <lab-tenant-id>

Then:
    uv run python -m automator.provision
    uv run python -m automator.provision --chat gpt-5.4 --chat-version 2026-03-05 \
        --embedding text-embedding-3-large --embedding-version 1

Why CLI instead of driving the portal in a browser: the portal/Foundry UI is a
multi-window, multi-auth, frequently-changing React app (it even bounces through
a GitHub sign-in for some model flows). `az` is stable, documented, and headless.
The only interactive step left is `az login`, which handles MFA the official way.
"""
import argparse
import json
import secrets
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, overload

from automator.env_writer import update_env

REGION = "eastus"
KIND = "AIServices"
ACCOUNT_SKU = "S0"
DEPLOY_SKU = "GlobalStandard"
DEPLOY_CAPACITY = 150

ROOT = Path(__file__).resolve().parent.parent
# Only this repo's .env is written by default. Copy the values into your app
# project yourself, or pass --env-file to target additional files explicitly.
DEFAULT_ENV_TARGETS = [
    ROOT / ".env",
]


def _log(msg: str) -> None:
    print(f"  [provision] {msg}", flush=True)


class AzError(RuntimeError):
    pass


@overload
def az(*args: str, parse: Literal[True] = True) -> dict[str, Any] | None: ...
@overload
def az(*args: str, parse: Literal[False]) -> str: ...
def az(*args: str, parse: bool = True) -> dict[str, Any] | str | None:
    """Run an `az` command. Returns parsed JSON (default) or raw stdout text."""
    cmd = ["az", *args]
    if parse:
        cmd += ["-o", "json"]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise AzError(f"`{' '.join(cmd)}` failed:\n{proc.stderr.strip()}")
    if not parse:
        return proc.stdout.strip()
    return json.loads(proc.stdout) if proc.stdout.strip() else None


def _require_login() -> dict:
    try:
        acct = az("account", "show")
    except AzError:
        raise SystemExit(
            "Not logged in. Run:\n"
            "  az login --tenant 347d1228-8668-4cf4-bf10-bb7b3abf9ccc\n"
            "then re-run this."
        )
    assert acct is not None, "az account show returned no output"
    _log(f"subscription: {acct['name']} | user: {acct['user']['name']}")
    return acct


def _generate_names() -> dict:
    stamp = datetime.now().strftime("%y%m%d%H%M")
    rand = secrets.token_hex(2)
    return {
        "resource_group": f"rg-{stamp}-{rand}",
        "account_name": f"aif{stamp}{rand}",   # also the openai.azure.com subdomain
    }


def _deploy_model(rg: str, account: str, name: str, version: str) -> None:
    _log(f"deploying model {name} (v{version})")
    az(
        "cognitiveservices", "account", "deployment", "create",
        "-g", rg, "-n", account,
        "--deployment-name", name,
        "--model-name", name,
        "--model-version", version,
        "--model-format", "OpenAI",
        "--sku-name", DEPLOY_SKU,
        "--sku-capacity", str(DEPLOY_CAPACITY),
        parse=False,
    )


def _env_values(api_key: str, endpoint: str, chat: str, embedding: str, api_version: str) -> dict:
    """The exact variable NAMES the consuming apps expect. Note both
    AZURE_OPENAI_API_VERSION (what the code reads) and the legacy
    AZURE_OPENAI_PREVIEW alias are written, and the judge deployment used by the
    day-10 eval scripts points at the chat model."""
    return {
        "AZURE_OPENAI_API_KEY": api_key,
        "AZURE_OPENAI_ENDPOINT": endpoint,
        "AZURE_OPENAI_MODEL": chat,
        "AZURE_OPENAI_EMBEDDING_MODEL": embedding,
        "AZURE_OPENAI_API_VERSION": api_version,
        "AZURE_OPENAI_PREVIEW": api_version,
        "AZURE_OPENAI_JUDGE_DEPLOYMENT": chat,
    }


def provision(chat: str, chat_version: str, embedding: str, embedding_version: str,
              api_version: str, env_targets: list) -> dict:
    acct = _require_login()
    names = _generate_names()
    rg, account = names["resource_group"], names["account_name"]
    _log(f"names -> rg={rg}  account={account}  region={REGION}")

    _log("creating resource group")
    az("group", "create", "-n", rg, "-l", REGION, parse=False)

    _log(f"creating {KIND} account ({ACCOUNT_SKU}) -- this takes ~1-2 min")
    az(
        "cognitiveservices", "account", "create",
        "-n", account, "-g", rg,
        "--kind", KIND, "--sku", ACCOUNT_SKU, "-l", REGION,
        "--custom-domain", account,   # gives the https://<account>.openai.azure.com/ endpoint
        "--yes",
        parse=False,
    )

    _deploy_model(rg, account, chat, chat_version)
    _deploy_model(rg, account, embedding, embedding_version)

    _log("reading key + endpoint")
    keys = az("cognitiveservices", "account", "keys", "list", "-n", account, "-g", rg)
    assert keys is not None, "az cognitiveservices account keys list returned no output"
    api_key = keys["key1"]
    endpoint = az("cognitiveservices", "account", "show", "-n", account, "-g", rg,
                  "--query", "properties.endpoint", parse=False).strip('"')
    if not endpoint or "openai.azure.com" not in endpoint:
        endpoint = f"https://{account}.openai.azure.com/"

    values = _env_values(api_key, endpoint, chat, embedding, api_version)
    written = []
    for target in env_targets:
        if not target.parent.exists():
            _log(f"skip (dir missing): {target}")
            continue
        update_env(values, env_path=target)
        written.append(str(target))
        _log(f"wrote {target}")

    # record identity so it can be refreshed / cleaned up later
    ROOT.joinpath("run_state", "resource.json").write_text(
        json.dumps({
            "subscription_id": acct.get("id", ""),
            "resource_group": rg,
            "account_name": account,
            "chat_deployment": chat,
            "embedding_deployment": embedding,
            "region": REGION,
        }, indent=2)
    )

    _log(f".env updated -> endpoint={endpoint} (key {len(api_key)} chars)")
    return {"resource_group": rg, "account_name": account, "endpoint": endpoint,
            "api_key_len": len(api_key), "written": written}


def main() -> None:
    ap = argparse.ArgumentParser(description="Provision Foundry resource + models via az, write .env")
    ap.add_argument("--chat", default="gpt-5.4")
    ap.add_argument("--chat-version", default="2026-03-05")
    ap.add_argument("--embedding", default="text-embedding-3-large")
    ap.add_argument("--embedding-version", default="1")
    ap.add_argument("--api-version", default="2024-12-01-preview")
    ap.add_argument("--env-file", action="append", type=Path, default=None,
                    help="target .env to write (repeatable). Overrides the defaults.")
    args = ap.parse_args()

    env_targets = args.env_file if args.env_file else DEFAULT_ENV_TARGETS

    result = provision(args.chat, args.chat_version, args.embedding,
                       args.embedding_version, args.api_version, env_targets)
    print("\n[DONE] Provisioned and wrote .env:")
    print(f"  resource group : {result['resource_group']}")
    print(f"  resource name  : {result['account_name']}")
    print(f"  endpoint       : {result['endpoint']}")
    print(f"  api key        : {result['api_key_len']} chars")
    print("  wrote env files:")
    for w in result["written"]:
        print(f"    - {w}")


if __name__ == "__main__":
    main()
