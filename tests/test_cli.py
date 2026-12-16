import json
import sys
from unittest.mock import patch

import pytest

from voiceguard.demo import main


def test_scripted_cli_stays_offline(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["demo", "--trace", "shift", "policy visitor"])
    with patch("voiceguard.providers.HTTPSConnection") as network:
        assert main() == 0
        network.assert_not_called()
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [row["outcome"] for row in rows] == ["denied", "success"]


def test_hosted_cli_fails_closed_without_config(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(sys, "argv", ["demo", "--hosted", "shift"])
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2
