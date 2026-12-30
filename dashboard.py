"""Streamlit entry point."""
import os
from pathlib import Path

from verishield.dashboard import main
from verishield.settings import load_dotenv

ROOT = Path(__file__).resolve().parent
if os.getenv("PYTEST_CURRENT_TEST") is None:
    load_dotenv(ROOT / ".env")

main(ROOT / "docs" / "THREAT_MODEL.md")
