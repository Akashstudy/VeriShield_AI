"""Public entry point. Hosted providers and local history are never enabled here."""

from pathlib import Path

from .dashboard import render


def main(threat_model: Path) -> None:
    render(public=True, threat_model=threat_model)
