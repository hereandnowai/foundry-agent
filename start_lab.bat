@echo off
REM =============================================================================
REM start_lab.bat - One-shot lab bootstrap (Windows)
REM
REM Steps:
REM   1. Start the upGrad Azure lab (automator.start_lab)  -> automatic
REM   2. az login --tenant ...                             -> MANUAL (browser + MFA)
REM   3. Provision Foundry resources (automator.provision) -> automatic
REM
REM Usage: double-click, or run `start_lab.bat` from a terminal.
REM =============================================================================
setlocal

set "TENANT_ID=347d1228-8668-4cf4-bf10-bb7b3abf9ccc"

REM Always run from the directory this script lives in (the repo root)
cd /d "%~dp0"

echo ==============================================
echo  STEP 1/3: Starting Azure Lab (automatic)
echo ==============================================
call uv run python -m automator.start_lab
if errorlevel 1 goto :fail

echo.
echo ==============================================
echo  STEP 2/3: Azure CLI login (MANUAL)
echo  A browser window will open - complete the
echo  sign-in + MFA, then return here.
echo ==============================================
call az login --tenant %TENANT_ID%
if errorlevel 1 goto :fail

echo.
echo ==============================================
echo  STEP 3/3: Provisioning resources (automatic)
echo ==============================================
call uv run python -m automator.provision
if errorlevel 1 goto :fail

echo.
echo Lab started, logged in, and resources provisioned.
pause
exit /b 0

:fail
echo.
echo *** FAILED - see output above. ***
pause
exit /b 1
