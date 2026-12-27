# foundry-agent

Provision a fresh Azure AI Foundry (AIServices) resource + model deployments for
the upGrad Azure lab, and write the connection details into `.env`.

The upGrad lab resets roughly every 8 hours (new session, credentials/MFA), so
this needs to be re-run each morning. Provisioning is done via the **Azure CLI**
(stable, headless) rather than by driving the portal in a browser (fragile).

## Morning routine

```bash
cd /Users/hnai/Desktop/foundry-agent
az login --tenant 347d1228-8668-4cf4-bf10-bb7b3abf9ccc   # browser + MFA, once per lab session
uv run python -m automator.provision                      # ~2 min -> writes .env
```

Sign in as the lab Azure account (`azure_credentials.json`) and complete MFA in
the browser popup. `provision.py` then creates everything and populates `.env`.

### Options

```bash
uv run python -m automator.provision \
  --chat gpt-5.4 --chat-version 2026-03-05 \
  --embedding text-embedding-3-large --embedding-version 1 \
  --api-version 2024-10-21
```

If a model/version is no longer in the catalog, `az` prints the valid options in
its error; pass the right `--chat-version` / `--embedding-version`.

## What ends up in `.env`

Written with the exact variable NAMES the course apps read:

```
AZURE_OPENAI_API_KEY=...
AZURE_OPENAI_ENDPOINT=https://<resource>.openai.azure.com/
AZURE_OPENAI_MODEL=gpt-5.4
AZURE_OPENAI_EMBEDDING_MODEL=text-embedding-3-large
AZURE_OPENAI_API_VERSION=2024-12-01-preview   # what the apps read
AZURE_OPENAI_PREVIEW=2024-12-01-preview        # legacy alias
AZURE_OPENAI_JUDGE_DEPLOYMENT=gpt-5.4          # day-10 eval scripts
```

By default it writes ONLY `foundry-agent/.env`. Copy those values into your app
project's `.env` yourself.

To also write other `.env` files directly, pass `--env-file` (repeatable):

```bash
uv run python -m automator.provision \
  --env-file /Users/hnai/Desktop/hexaware-upgrad-agentic-ai-101-prof/.env
```

## Verify it works

```bash
uv run python - <<'PY'
import os, json, urllib.request
from dotenv import load_dotenv
load_dotenv()
ep=os.environ['AZURE_OPENAI_ENDPOINT'].rstrip('/'); key=os.environ['AZURE_OPENAI_API_KEY']
dep=os.environ['AZURE_OPENAI_MODEL']; ver=os.environ['AZURE_OPENAI_PREVIEW']
url=f'{ep}/openai/deployments/{dep}/chat/completions?api-version={ver}'
body=json.dumps({'messages':[{'role':'user','content':'say pong'}],'max_completion_tokens':16}).encode()
req=urllib.request.Request(url, data=body, headers={'api-key':key,'Content-Type':'application/json'})
print(json.load(urllib.request.urlopen(req))['choices'][0]['message']['content'])
PY
```

## Lab specifics (as of 2026-07-10)

- Tenant: `347d1228-8668-4cf4-bf10-bb7b3abf9ccc`
- Subscription: `npupgradl-1696605872623` (`fe2c3e3a-f3e9-4ea7-a426-4b95614040f7`)
- Region: `eastus`, kind `AIServices`, account SKU `S0`
- Deployments: `GlobalStandard`, capacity 150

## Notes

- The last provisioned resource's identity is saved to `run_state/resource.json`.
- `automator/replay.py` re-reads key/endpoint from an already-provisioned resource
  via a saved browser session (`run_state/auth_state.json`) -- a fallback; the CLI
  path above is the primary flow.
- Old resources pile up across days; clean up with `az group delete -n <rg> --yes`.
