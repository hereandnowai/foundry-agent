#!/usr/bin/env bash
# =============================================================================
# start_lab.sh — One-shot lab bootstrap (macOS / Linux)
#
# Steps:
#   1. Start the upGrad Azure lab (automator.start_lab)  -> automatic
#   2. az login --tenant ...                             -> MANUAL (browser + MFA)
#   3. Provision Foundry resources (automator.provision) -> automatic
#
# Usage:
#   ./start_lab.sh
# =============================================================================
set -euo pipefail

TENANT_ID="347d1228-8668-4cf4-bf10-bb7b3abf9ccc"

# Always run from the directory this script lives in (the repo root)
cd "$(dirname "$0")"

echo "=============================================="
echo " STEP 1/3: Starting Azure Lab (automatic)"
echo "=============================================="
uv run python -m automator.start_lab

echo ""
echo "=============================================="
echo " STEP 2/3: Azure CLI login (MANUAL)"
echo " A browser window will open - complete the"
echo " sign-in + MFA, then return here."
echo "=============================================="
az login --tenant "$TENANT_ID"

echo ""
echo "=============================================="
echo " STEP 3/3: Provisioning resources (automatic)"
echo "=============================================="
uv run python -m automator.provision

echo ""
echo "✅ Lab started, logged in, and resources provisioned."
