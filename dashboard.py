"""Streamlit entry point."""
from pathlib import Path

from verishield.dashboard import main

main(Path(__file__).resolve().parent / "docs" / "THREAT_MODEL.md")
