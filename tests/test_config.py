"""Configuration validation: the app must not start misconfigured."""

from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from app.config import ConfigError, load_settings

FAKE_HASH = "$argon2id$v=19$m=65536,t=3,p=4$fake"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for name in (
        "NXRAY_ADMIN_USER",
        "NXRAY_ADMIN_PASSWORD_HASH",
        "NXRAY_SECRET_KEY",
        "NXRAY_HTTPS",
        "NXRAY_ENABLE_HTTPS",
        "NXRAY_HTTPS_PORT",
        "NXRAY_SESSION_HOURS",
        "NXRAY_SESSION_MAX_HOURS",
        "NXRAY_LOGIN_MAX_ATTEMPTS",
        "NXRAY_LOGIN_LOCKOUT_MINUTES",
        "NXRAY_LOG_LEVEL",
        "NXRAY_HISTORY_INTERVAL",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("NXRAY_DATA_DIR", str(tmp_path))


def test_missing_password_hash_refuses_to_start() -> None:
    with pytest.raises(ConfigError) as excinfo:
        load_settings()
    # The error has to say how to fix it, not just what is wrong.
    assert "app.hashpw" in str(excinfo.value)


def test_plaintext_password_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NXRAY_ADMIN_PASSWORD_HASH", "hunter2")
    with pytest.raises(ConfigError) as excinfo:
        load_settings()
    assert "Argon2" in str(excinfo.value)


def test_defaults(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("NXRAY_ADMIN_PASSWORD_HASH", FAKE_HASH)
    settings = load_settings()
    assert settings.admin_user == "admin"
    assert settings.https_only is False
    assert settings.session_hours == 12
    assert settings.session_max_hours == 168
    assert settings.login_max_attempts == 5
    assert settings.login_lockout_minutes == 15
    assert settings.log_level == "INFO"
    assert settings.db_path == tmp_path / "nxray.db"


def test_secret_key_is_generated_private_and_reused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("NXRAY_ADMIN_PASSWORD_HASH", FAKE_HASH)

    first = load_settings()
    key_file = tmp_path / "secret_key"
    assert first.secret_key
    assert key_file.exists()
    assert stat.S_IMODE(key_file.stat().st_mode) == 0o600

    # A restart must reuse the stored key, or every restart logs everyone out.
    assert load_settings().secret_key == first.secret_key


def test_data_folder_is_owner_only_and_the_key_is_never_looser(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("NXRAY_ADMIN_PASSWORD_HASH", FAKE_HASH)
    data = tmp_path / "fresh"
    monkeypatch.setenv("NXRAY_DATA_DIR", str(data))
    old_umask = os.umask(0o022)
    try:
        load_settings()
    finally:
        os.umask(old_umask)
    assert stat.S_IMODE(data.stat().st_mode) == 0o700
    assert stat.S_IMODE((data / "secret_key").stat().st_mode) == 0o600

    # A folder made earlier with the default mode is tightened too.
    data.chmod(0o755)
    load_settings()
    assert stat.S_IMODE(data.stat().st_mode) == 0o700


def test_explicit_secret_key_wins(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("NXRAY_ADMIN_PASSWORD_HASH", FAKE_HASH)
    monkeypatch.setenv("NXRAY_SECRET_KEY", "operator-chosen")
    assert load_settings().secret_key == "operator-chosen"
    assert not (tmp_path / "secret_key").exists()


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("NXRAY_SESSION_HOURS", "twelve"),
        ("NXRAY_SESSION_HOURS", "0"),
        ("NXRAY_SESSION_MAX_HOURS", "0"),
        ("NXRAY_SESSION_MAX_HOURS", "9000"),
        ("NXRAY_LOGIN_MAX_ATTEMPTS", "1000"),
        ("NXRAY_HTTPS", "maybe"),
        ("NXRAY_LOG_LEVEL", "LOUD"),
    ],
)
def test_bad_setting_is_reported_by_name(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv("NXRAY_ADMIN_PASSWORD_HASH", FAKE_HASH)
    monkeypatch.setenv(name, value)
    with pytest.raises(ConfigError) as excinfo:
        load_settings()
    assert name in str(excinfo.value)


def test_https_setting_is_read(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NXRAY_ADMIN_PASSWORD_HASH", FAKE_HASH)
    monkeypatch.setenv("NXRAY_HTTPS", "true")
    assert load_settings().https_only is True


def test_built_in_https_is_off_by_default(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("NXRAY_ADMIN_PASSWORD_HASH", FAKE_HASH)
    settings = load_settings()
    assert settings.enable_https is False and settings.https_only is False
    assert settings.https_port == 8443 and settings.tls_dir == tmp_path / "tls"


def test_built_in_https_turns_on_the_secure_cookie(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NXRAY_ADMIN_PASSWORD_HASH", FAKE_HASH)
    monkeypatch.setenv("NXRAY_ENABLE_HTTPS", "yes")
    monkeypatch.setenv("NXRAY_HTTPS_PORT", "9443")
    settings = load_settings()
    assert settings.enable_https and settings.https_only and settings.https_port == 9443
    # An explicit NXRAY_HTTPS still wins.
    monkeypatch.setenv("NXRAY_HTTPS", "false")
    assert load_settings().https_only is False


@pytest.mark.parametrize(
    ("name", "value"), [("NXRAY_ENABLE_HTTPS", "maybe"), ("NXRAY_HTTPS_PORT", "0")]
)
def test_bad_https_settings_are_refused(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv("NXRAY_ADMIN_PASSWORD_HASH", FAKE_HASH)
    monkeypatch.setenv(name, value)
    with pytest.raises(ConfigError, match=name):
        load_settings()


def test_history_interval_defaults_to_a_minute(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NXRAY_ADMIN_PASSWORD_HASH", FAKE_HASH)
    assert load_settings().history_interval == 60


@pytest.mark.parametrize("value, expected", [("0", 0), ("10", 10), ("300", 300)])
def test_history_interval_accepts_off_or_ten_seconds_and_up(
    monkeypatch: pytest.MonkeyPatch, value: str, expected: int
) -> None:
    monkeypatch.setenv("NXRAY_ADMIN_PASSWORD_HASH", FAKE_HASH)
    monkeypatch.setenv("NXRAY_HISTORY_INTERVAL", value)
    assert load_settings().history_interval == expected


@pytest.mark.parametrize("value", ["5", "-1", "3601", "often"])
def test_history_interval_outside_its_range_is_refused(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("NXRAY_ADMIN_PASSWORD_HASH", FAKE_HASH)
    monkeypatch.setenv("NXRAY_HISTORY_INTERVAL", value)
    with pytest.raises(ConfigError) as excinfo:
        load_settings()
    assert "NXRAY_HISTORY_INTERVAL" in str(excinfo.value)
