"""Process settings with fallbacks for existing local installations."""

import os
from pathlib import Path


def load_dotenv(env_path: Path) -> None:
    """Load simple KEY=VALUE entries from a local .env file without overriding process env."""
    if not env_path.is_file():
        return
    try:
        lines = env_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key or not key.replace("_", "").isalnum():
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        os.environ.setdefault(key, value)


def read_setting(suffix: str, default: str | None = None) -> str | None:
    value = os.getenv(f"VERISHIELD_{suffix}")
    if value is not None:
        return value
    return os.getenv(f"VOICEGUARD_{suffix}", default)
