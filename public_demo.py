"""Streamlit Community Cloud entry point."""
from pathlib import Path

from voiceguard.showcase import main

main(Path(__file__).resolve().parent / "docs" / "THREAT_MODEL.md")
