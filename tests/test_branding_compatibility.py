"""Keep existing provider settings and local reports reachable after the rename."""

from pathlib import Path

from verishield.evalforge import run_suite
from verishield.providers import GeminiProvider
from verishield.settings import read_setting
from verishield.storage import database_path, latest_report, save_report


def test_gemini_environment_survives_package_rename(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-test-key")
    monkeypatch.setenv("VOICEGUARD_GEMINI_MODEL", "gemini-legacy-model")
    monkeypatch.delenv("VERISHIELD_GEMINI_MODEL", raising=False)
    assert GeminiProvider.from_environment().model == "gemini-legacy-model"

    monkeypatch.setenv("VERISHIELD_GEMINI_MODEL", "gemini-current-model")
    assert GeminiProvider.from_environment().model == "gemini-current-model"


def test_legacy_hosted_switch_and_explicit_current_setting(monkeypatch):
    monkeypatch.setenv("VOICEGUARD_ENABLE_LOCAL_HOSTED", "1")
    monkeypatch.delenv("VERISHIELD_ENABLE_LOCAL_HOSTED", raising=False)
    assert read_setting("ENABLE_LOCAL_HOSTED") == "1"
    monkeypatch.setenv("VERISHIELD_ENABLE_LOCAL_HOSTED", "0")
    assert read_setting("ENABLE_LOCAL_HOSTED") == "0"


def test_existing_sqlite_reports_are_opened_in_place(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("VERISHIELD_DB", raising=False)
    monkeypatch.delenv("VOICEGUARD_DB", raising=False)
    assert database_path() == Path("var/verishield.sqlite3")

    monkeypatch.setenv("VOICEGUARD_DB", "var/voiceguard.sqlite3")
    saved = run_suite()
    save_report(saved)
    monkeypatch.delenv("VOICEGUARD_DB")
    assert database_path() == Path("var/voiceguard.sqlite3")
    assert latest_report() == saved

    monkeypatch.setenv("VOICEGUARD_DB", "var/older-override.sqlite3")
    monkeypatch.setenv("VERISHIELD_DB", "var/configured.sqlite3")
    assert database_path() == Path("var/configured.sqlite3")
