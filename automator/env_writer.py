from pathlib import Path

from automator.config import ENV_PATH


def update_env(values: dict[str, str], env_path: Path = ENV_PATH) -> None:
    lines = env_path.read_text().splitlines() if env_path.exists() else []
    keys_seen = set()
    updated = []

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            updated.append(line)
            continue
        key = stripped.split("=", 1)[0].strip()
        if key in values:
            updated.append(f"{key}={values[key]}")
            keys_seen.add(key)
        else:
            updated.append(line)

    for key, value in values.items():
        if key not in keys_seen:
            updated.append(f"{key}={value}")

    env_path.write_text("\n".join(updated) + "\n")
