"""Launch a persistent Chromium process with a CDP debug port so short-lived
step.py invocations can attach/detach without losing page state."""
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent.parent
CDP_PORT_FILE = ROOT / "run_state" / "cdp_port.txt"
USER_DATA_DIR = ROOT / "run_state" / "chrome_profile"
PORT = 9333


def main() -> None:
    with sync_playwright() as p:
        exe = p.chromium.executable_path

    USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
    CDP_PORT_FILE.write_text(str(PORT))

    proc = subprocess.Popen(
        [
            exe,
            f"--remote-debugging-port={PORT}",
            f"--user-data-dir={USER_DATA_DIR}",
            "--no-first-run",
            "--no-default-browser-check",
            "--headless",
            "--disable-gpu",
            "--window-size=1400,1000",
        ]
    )
    print(f"chromium pid={proc.pid} cdp_port={PORT}", flush=True)
    proc.wait()


if __name__ == "__main__":
    main()
