"""
Deploy ADDITIONAL model deployments onto the Foundry resource that
`automator.provision` already created, without re-provisioning anything.

Why this exists: `provision.py` creates one chat model and one embedding model
and names each deployment after the model. Some course material needs a SECOND
chat model — e.g. day-15's 04_teams.py hands a fast model to the writer agent
and a stronger one to the reviewer — so the deployment name has to be chosen
independently of the model name.

Prereq (once per lab session, ~8h):
    az login --tenant <lab-tenant-id>

Discover what the resource can actually serve:
    uv run python -m automator.deploy_extra --list

Deploy one:
    uv run python -m automator.deploy_extra \
        --deployment-name writer-fast --model-name <name> --model-version <ver>

Deploy the day-15 pair and write the two env vars 04_teams.py reads:
    uv run python -m automator.deploy_extra --team-pair \
        --writer-model <name> --writer-version <ver> \
        --reviewer-model <name> --reviewer-version <ver>
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from automator.env_writer import update_env

DEPLOY_SKU = "GlobalStandard"
DEPLOY_CAPACITY = 150
ROOT = Path(__file__).resolve().parent.parent


def _log(msg: str) -> None:
    print(f"  [deploy_extra] {msg}", flush=True)


def az(*args: str, parse: bool = True) -> Any:
    """Run an `az` command, returning parsed JSON (or raw text)."""
    result = subprocess.run(["az", *args, "-o", "json"], capture_output=True, text=True)
    if result.returncode != 0:
        message = "\n".join(
            line for line in result.stderr.splitlines()
            if "SyntaxWarning" not in line and "invalid escape" not in line
            and not line.startswith(("  ", '"""')) and line.strip()
        )
        raise RuntimeError(message[:600] or "az failed with no message")
    if not parse or not result.stdout.strip():
        return result.stdout
    return json.loads(result.stdout)


def find_resource() -> tuple[str, str]:
    """Locate the AIServices account provisioned for this lab session."""
    try:
        accounts = az("resource", "list", "--resource-type",
                      "Microsoft.CognitiveServices/accounts")
    except RuntimeError as error:
        if "AuthorizationFailed" in str(error) or "ExpiredAuthenticationToken" in str(error):
            raise SystemExit(
                "\n  The lab session has expired — `az` is still signed in with a cached\n"
                "  token, but the subscription behind it no longer grants access.\n\n"
                "  Restart it, then re-run this command:\n"
                "      cd /Users/hnai/Desktop/foundry-agent && ./start_lab.sh\n"
            ) from error
        raise
    if not accounts:
        raise SystemExit(
            "No Cognitive Services account found.\n"
            "Either the lab session has expired (run ./start_lab.sh) or\n"
            "`automator.provision` has not been run yet."
        )
    account = accounts[0]
    return account["name"], account["resourceGroup"]


def list_models(account: str, rg: str) -> None:
    """Print what this resource is actually allowed to deploy."""
    models = az("cognitiveservices", "account", "list-models", "-n", account, "-g", rg)
    _log(f"{len(models)} model(s) available on {account}\n")
    print(f"  {'MODEL':<40} {'VERSION':<14} {'FORMAT':<12} SKUS")
    print("  " + "-" * 90)
    for model in sorted(models, key=lambda m: (m.get("format", ""), m.get("name", ""))):
        skus = ",".join(sorted({s.get("name", "") for s in (model.get("skus") or [])}))
        print(f"  {model.get('name', ''):<40} {model.get('version', ''):<14} "
              f"{model.get('format', ''):<12} {skus[:44]}")
    print("\n  NOTE the FORMAT column. It is 'OpenAI' for OpenAI models and something")
    print("  else for Foundry Models (DeepSeek, Meta, Mistral...). Pass the exact")
    print("  value with --model-format when deploying a non-OpenAI model.")


def deploy(account: str, rg: str, deployment_name: str, model_name: str,
           model_version: str, model_format: str, capacity: int) -> None:
    """Create one deployment. The deployment NAME is chosen independently."""
    _log(f"deploying {model_name} v{model_version} as '{deployment_name}' "
         f"({model_format}, {DEPLOY_SKU} x{capacity})")
    az(
        "cognitiveservices", "account", "deployment", "create",
        "-g", rg, "-n", account,
        "--deployment-name", deployment_name,
        "--model-name", model_name,
        "--model-version", model_version,
        "--model-format", model_format,
        "--sku-name", DEPLOY_SKU,
        "--sku-capacity", str(capacity),
        parse=False,
    )
    _log(f"'{deployment_name}' created")


def show_deployments(account: str, rg: str) -> None:
    deployments = az("cognitiveservices", "account", "deployment", "list",
                     "-n", account, "-g", rg)
    print(f"\n  {'DEPLOYMENT':<26} {'MODEL':<26} {'VERSION':<14} {'CAP':>5}")
    print("  " + "-" * 76)
    for d in deployments:
        model = d["properties"]["model"]
        print(f"  {d['name']:<26} {model.get('name', ''):<26} "
              f"{model.get('version', ''):<14} {(d.get('sku') or {}).get('capacity', ''):>5}")


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Deploy extra models onto the existing Foundry resource")
    ap.add_argument("--list", action="store_true",
                    help="list every model this resource can deploy, then exit")
    ap.add_argument("--deployment-name")
    ap.add_argument("--model-name")
    ap.add_argument("--model-version")
    ap.add_argument("--model-format", default="OpenAI",
                    help="OpenAI for OpenAI models; see --list for others")
    ap.add_argument("--capacity", type=int, default=DEPLOY_CAPACITY)

    ap.add_argument("--team-pair", action="store_true",
                    help="deploy a writer/reviewer pair and write the two env vars "
                         "day-15's 04_teams.py reads")
    ap.add_argument("--writer-model")
    ap.add_argument("--writer-version")
    ap.add_argument("--writer-format", default="OpenAI")
    ap.add_argument("--reviewer-model")
    ap.add_argument("--reviewer-version")
    ap.add_argument("--reviewer-format", default="OpenAI")
    ap.add_argument("--env-file", action="append", type=Path,
                    default=None, help="extra .env files to update (repeatable)")
    args = ap.parse_args()

    account, rg = find_resource()
    _log(f"resource {account} (resource group {rg})")

    if args.list:
        list_models(account, rg)
        return

    if args.team_pair:
        missing = [n for n, v in [("--writer-model", args.writer_model),
                                  ("--writer-version", args.writer_version),
                                  ("--reviewer-model", args.reviewer_model),
                                  ("--reviewer-version", args.reviewer_version)] if not v]
        if missing:
            raise SystemExit(f"--team-pair needs: {', '.join(missing)}\n"
                             f"Run with --list first to see valid names and versions.")
        deploy(account, rg, "writer-fast", args.writer_model,
               args.writer_version, args.writer_format, args.capacity)
        deploy(account, rg, "reviewer-strong", args.reviewer_model,
               args.reviewer_version, args.reviewer_format, args.capacity)

        targets = args.env_file or [ROOT / ".env"]
        for target in targets:                               # update_env(values, env_path)
            update_env({"WRITER_DEPLOYMENT": "writer-fast",
                        "REVIEWER_DEPLOYMENT": "reviewer-strong"}, target)
            _log(f"wrote WRITER_DEPLOYMENT / REVIEWER_DEPLOYMENT to {target}")
        show_deployments(account, rg)
        return

    if not (args.deployment_name and args.model_name and args.model_version):
        raise SystemExit("Give --deployment-name, --model-name and --model-version,\n"
                         "or use --team-pair, or --list to see what is available.")

    deploy(account, rg, args.deployment_name, args.model_name,
           args.model_version, args.model_format, args.capacity)
    show_deployments(account, rg)


if __name__ == "__main__":
    main()
