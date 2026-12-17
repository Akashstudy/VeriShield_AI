"""Process settings with fallbacks for existing local installations."""

import os


def read_setting(suffix: str, default: str | None = None) -> str | None:
    value = os.getenv(f"VERISHIELD_{suffix}")
    if value is not None:
        return value
    return os.getenv(f"VOICEGUARD_{suffix}", default)
