"""Self-update of an NXray that runs on the Nexus switch itself (issue #126): no Docker, the
release list on GitHub, and the install tool's ``update`` run through sudo."""

from __future__ import annotations

import re
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import update
from app.config import Settings, load_settings
from app.db import init_db, open_db
from app.on_switch import local_update_command
from tests.conftest import TEST_PASSWORD, with_settings


@pytest.fixture
def conn(tmp_path: Path):
    path = tmp_path / "u.db"
    init_db(path)
    with open_db(path) as c:
        yield c


@pytest.fixture
def no_docker(monkeypatch: pytest.MonkeyPatch) -> None:
    """Nothing here may ask Docker or the registry: there is none on the switch."""
    monkeypatch.setattr(update, "_docker", lambda *a, **k: pytest.fail("touched docker"))
    monkeypatch.setattr(update, "ghcr_digest", lambda tag: pytest.fail("asked ghcr.io"))


@pytest.fixture
def releases(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    names = ["v0.4.0", "v0.4.1-beta.1", "v0.4.1-beta.2"]
    monkeypatch.setattr(update, "github_releases", lambda: names)
    return names


def _running(monkeypatch: pytest.MonkeyPatch, version: str) -> None:
    monkeypatch.setattr(update, "running_version", lambda: version)


# ---- settings ---------------------------------------------------------------------------


def test_on_switch_is_off_by_default_and_turned_on_by_the_tool(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("NXRAY_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("NXRAY_ADMIN_PASSWORD_HASH", "$argon2id$x")
    monkeypatch.delenv("NXRAY_ON_SWITCH", raising=False)
    monkeypatch.delenv("NXRAY_ENABLE_SELF_UPDATE", raising=False)
    loaded = load_settings()
    assert loaded.on_switch is False and loaded.update_enabled is False
    monkeypatch.setenv("NXRAY_ON_SWITCH", "true")
    loaded = load_settings()
    assert loaded.on_switch is True and loaded.update_enabled is True
    assert loaded.enable_self_update is False, "the Docker opt-in is separate"


# ---- the check --------------------------------------------------------------------------


def test_the_check_ranks_github_releases_and_never_asks_docker(
    no_docker, releases, conn, monkeypatch
) -> None:
    _running(monkeypatch, "0.3.0")
    assert update.check_for_updates(conn, on_switch=True) == "available"
    state = update.current_state(conn)
    assert state.available and state.target_version == "0.4.0"
    assert state.latest_version == "0.4.0" and state.latest_checked_at


def test_a_running_release_with_betas_off_is_current_and_names_the_newest(
    no_docker, releases, conn, monkeypatch
) -> None:
    _running(monkeypatch, "0.4.0")
    assert update.check_for_updates(conn, on_switch=True) == "current"
    state = update.current_state(conn)
    assert not state.available and state.latest_version == "0.4.0"


def test_betas_on_offers_the_newest_beta(no_docker, releases, conn, monkeypatch) -> None:
    _running(monkeypatch, "0.4.0")
    update.set_include_beta(conn, True)
    assert update.check_for_updates(conn, on_switch=True) == "available"
    state = update.current_state(conn)
    assert state.target_version == "0.4.1-beta.2" and state.latest_version == "0.4.1-beta.2"


def test_github_not_answering_is_said_and_keeps_a_pending_update(
    no_docker, releases, conn, monkeypatch
) -> None:
    _running(monkeypatch, "0.3.0")
    update.check_for_updates(conn, on_switch=True)
    monkeypatch.setattr(update, "github_releases", lambda: None)
    assert "api.github.com" in update.check_for_updates(conn, on_switch=True)
    assert update.current_state(conn).available is True


def test_the_release_list_is_read_with_certifi_s_authorities(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Python's own list of authorities is empty on the switch; certifi's is not."""
    import certifi

    used: dict[str, object] = {}

    class _Answer:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self) -> bytes:
            return b'[{"tag_name": "v0.4.0", "draft": false}]'

    def fake_urlopen(req, timeout, context):
        used["context"] = context
        return _Answer()

    def fake_context(cafile=None):
        used["cafile"] = cafile
        return "context"

    monkeypatch.setattr(update.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(update.ssl, "create_default_context", fake_context)
    assert update.github_releases() == ["v0.4.0"]
    assert used == {"cafile": certifi.where(), "context": "context"}


def test_the_daily_check_runs_on_the_switch_without_the_docker_opt_in(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    started: list[object] = []
    monkeypatch.setattr(update.threading, "Thread", lambda **kw: started.append(kw) or _NoRun())
    update.start_background_checker(settings)
    assert started == [], "off for an ordinary install"
    update.start_background_checker(with_settings(settings, on_switch=True))
    assert len(started) == 1


class _NoRun:
    def start(self) -> None:
        pass


# ---- the command ------------------------------------------------------------------------


def test_the_command_is_the_install_tool_through_sudo_with_a_checked_version() -> None:
    assert local_update_command("0.4.1-beta.2") == [
        "sudo",
        "-n",
        "sh",
        "/bootflash/nxray-switch/nxray-switch.sh",
        "update",
        "--version",
        "0.4.1-beta.2",
    ]
    for bad in ("", "latest", "0.4.0; reboot", "0.4", "$(id)"):
        with pytest.raises(ValueError):
            local_update_command(bad)


class _FakeProc:
    def __init__(self, code: int = 0) -> None:
        self.code = code

    def wait(self, timeout: float | None = None) -> int:
        return self.code


def _popen(monkeypatch: pytest.MonkeyPatch, *, output: bytes = b"", code: int = 0, fail=None):
    """Replace subprocess.Popen; the 'tool' writes ``output`` to the log it is given."""
    seen: list[dict] = []

    def fake(command, **kwargs):
        if fail:
            raise fail
        kwargs["stdout"].write(output)
        seen.append({"command": command, **kwargs})
        return _FakeProc(code)

    monkeypatch.setattr(subprocess, "Popen", fake)
    return seen


def test_update_now_starts_the_tool_detached_with_a_clean_environment(
    conn, tmp_path, monkeypatch
) -> None:
    update._set(conn, available=1, target_tag="beta", target_version="0.4.1-beta.2")
    seen = _popen(monkeypatch)
    proc, error = update.start_switch_update(conn, tmp_path / "update.log")
    assert error is None and proc is not None
    (call,) = seen
    assert call["command"][-3:] == ["update", "--version", "0.4.1-beta.2"]
    assert call["start_new_session"] is True, "the tool stops this process; it must outlive it"
    assert call["stdin"] == subprocess.DEVNULL
    assert set(call["env"]) == {"PATH"}, "no PYTHONPATH or NXRAY_* for the NXray it starts"
    assert update.current_state(conn).in_progress is True


def test_a_start_that_cannot_run_sudo_leaves_nothing_in_progress(
    conn, tmp_path, monkeypatch
) -> None:
    update._set(conn, available=1, target_version="0.4.1")
    _popen(monkeypatch, fail=FileNotFoundError("sudo"))
    proc, error = update.start_switch_update(conn, tmp_path / "update.log")
    assert proc is None and error and "sudo" in error
    state = update.current_state(conn)
    assert not state.in_progress and "could not start the update" in state.last_result


def test_an_update_with_no_chosen_version_is_refused(conn, tmp_path, monkeypatch) -> None:
    seen = _popen(monkeypatch)
    proc, error = update.start_switch_update(conn, tmp_path / "update.log")
    assert proc is None and error and seen == []
    assert update.current_state(conn).in_progress is False


def _watch(tmp_path: Path, output: str, code: int):
    path = tmp_path / "w.db"
    init_db(path)
    log_path = tmp_path / "update.log"
    log_path.write_text(output)
    with open_db(path) as c:
        update._set(c, in_progress=1, available=1, started_at=time.time())
    update.watch_switch_update(path, _FakeProc(code), log_path)  # type: ignore[arg-type]
    with open_db(path) as c:
        return update.current_state(c)


def test_a_tool_that_fails_before_stopping_nxray_shows_what_it_printed(tmp_path) -> None:
    state = _watch(
        tmp_path,
        "Downloading NXray 0.4.1 (about 65 MB)...\ncould not download https://x/nxray-switch.tgz\n",
        1,
    )
    assert not state.in_progress and state.available, "Update now stays on offer"
    assert "could not download" in state.last_result


def test_sudo_asking_for_a_password_is_shown(tmp_path) -> None:
    state = _watch(tmp_path, "sudo: a password is required\n", 1)
    assert "a password is required" in state.last_result and not state.in_progress


def test_a_tool_that_exits_cleanly_with_this_nxray_still_alive_is_not_a_success(tmp_path) -> None:
    state = _watch(tmp_path, "Updated to NXray 0.4.1.\n", 0)
    assert state.last_result != "success" and "not replaced" in state.last_result


# ---- the NXray that comes up -------------------------------------------------------------


def test_the_new_version_records_the_success(conn, tmp_path, monkeypatch) -> None:
    _running(monkeypatch, "0.4.1-beta.2")
    update._set(
        conn, in_progress=1, available=1, started_at=time.time(), target_version="0.4.1-beta.2"
    )
    update.finish_pending_update(conn, switch_log=tmp_path / "update.log")
    state = update.current_state(conn)
    assert state.last_result == "success" and not state.in_progress and not state.available


def test_the_old_version_put_back_says_what_the_tool_printed(
    conn, tmp_path, monkeypatch, no_docker
) -> None:
    _running(monkeypatch, "0.4.0")
    log_path = tmp_path / "update.log"
    log_path.write_text("The new version did not start; putting the old one back.\n")
    update._set(conn, in_progress=1, available=1, started_at=time.time(), target_version="0.4.1")
    update.finish_pending_update(conn, switch_log=log_path)
    state = update.current_state(conn)
    assert not state.in_progress and state.available, "Update now stays on offer"
    assert "v0.4.0 is running, not v0.4.1" in state.last_result
    assert "putting the old one back" in state.last_result


def test_a_stalled_update_on_the_switch_names_the_command_to_run_by_hand(conn) -> None:
    update._set(conn, in_progress=1, started_at=time.time() - 7200)
    update.reap_stalled_update(conn, on_switch=True)
    state = update.current_state(conn)
    assert not state.in_progress and "nxray-switch.sh update" in state.last_result
    assert "docker" not in state.last_result.lower()


def test_a_recent_update_on_the_switch_is_left_running(conn) -> None:
    update._set(conn, in_progress=1, started_at=time.time() - 600)
    update.reap_stalled_update(conn, on_switch=True)
    assert update.current_state(conn).in_progress is True, "the tool may still be downloading"


# ---- the Settings page -------------------------------------------------------------------


def _csrf(client: TestClient) -> str:
    match = re.search(r'name="csrf" value="([0-9a-f]+)"', client.get("/account").text)
    assert match
    return match.group(1)


def _text(response) -> str:
    """The Updates card of the Settings page as plain text (the page's other cards, such as the
    HTTPS one, have their own words about Docker)."""
    card = response.text.split('<h2 class="card-title">Updates</h2>', 1)[1].split("</section>")[0]
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", card))


def _page(response) -> str:
    """The whole page as plain text, for the notices above the cards."""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", response.text))


@pytest.fixture
def admin(
    settings: Settings,
    make_client: Callable[[Settings], TestClient],
    no_docker,
    releases,
    monkeypatch,
) -> TestClient:
    _running(monkeypatch, "0.3.0")
    client = make_client(with_settings(settings, on_switch=True))
    client.post("/login", data={"username": "admin", "password": TEST_PASSWORD})
    return client


def test_the_card_speaks_of_the_switch_not_docker(admin: TestClient) -> None:
    text = _text(admin.get("/settings"))
    assert "NXray runs on this switch" in text and "GitHub's list of releases" in text
    assert "nxray-switch.sh update" in text, "the by-hand steps are on the page"
    assert "docker compose" not in text and "NXRAY_ENABLE_SELF_UPDATE" not in text
    assert "Newest not checked yet" in text and "Running v" in text
    assert 'action="/settings/update/check"' in admin.get("/settings").text


def test_check_now_shows_the_newest_and_offers_update_now(admin: TestClient) -> None:
    response = admin.post("/settings/update/check", data={"csrf": _csrf(admin)})
    text = _text(response)
    assert "NXray v0.4.0 is available." in text and "Newest v0.4.0 newer" in text
    assert "downloads its switch package" in text and "old version keeps running" in text
    assert 'action="/settings/update/apply"' in response.text
    assert ":beta" not in text and "docker" not in text.lower()


def test_update_now_starts_the_update_on_the_switch(
    admin: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    started: list[Path] = []
    from app.routes import settings_page

    monkeypatch.setattr(settings_page, "apply_switch_update", lambda path: started.append(path))
    monkeypatch.setattr(settings_page, "apply_update", lambda path: pytest.fail("used Docker"))
    admin.post("/settings/update/check", data={"csrf": _csrf(admin)})
    response = admin.post("/settings/update/apply", data={"csrf": _csrf(admin)})
    assert response.status_code == 200 and len(started) == 1
    assert "The switch downloads the new version" in _page(response)


def test_a_failed_update_shows_until_dismissed(admin: TestClient, settings: Settings) -> None:
    with open_db(settings.db_path) as c:
        update._set(c, last_result="could not download x", last_result_at=time.time())
    assert "The update failed: could not download x" in _text(admin.get("/settings"))
    admin.post("/settings/update/dismiss", data={"csrf": _csrf(admin)})
    assert "could not download x" not in admin.get("/settings").text


def test_an_update_in_progress_says_what_the_switch_is_doing(
    admin: TestClient, settings: Settings
) -> None:
    with open_db(settings.db_path) as c:
        update._set(c, in_progress=1, started_at=time.time(), target_version="0.4.0")
    page = admin.get("/settings")
    assert "the switch is downloading v0.4.0" in _text(page)
    assert 'http-equiv="refresh"' in page.text


def test_the_beta_switch_on_the_switch_has_no_docker_words(admin: TestClient) -> None:
    response = admin.post(
        "/settings/update/beta", data={"csrf": _csrf(admin), "include_beta": "on"}
    )
    assert "Beta versions are now included. NXray v0.4.1-beta.2 is available." in _page(response)
    card = _text(response)
    assert "docker-compose.yml" not in card and "NXRAY_TAG" not in card
