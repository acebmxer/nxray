"""Automatic config backups, and the notice for a change made outside NXray (#185).

**Scheduled backups.** An admin picks, per switch, how often NXray takes a
backup of the running configuration (every day, or every week), at which hour
on the clock of the time zone chosen on the Settings page, and how many
scheduled backups to keep. History reads the switch every minute
(``app/history.py``); on the read after a scheduled moment passed with no
backup since, the configuration that read fetched is stored as a backup by
``SCHEDULED_BY`` and, when the switch's role allows it (security and config
changes on), a checkpoint is made for it, so it can be rolled back to like one
taken by hand. Only scheduled backups are ever deleted to keep the newest
``keep`` of them; a backup taken by hand stays until someone deletes it.

**The outside-change notice.** On the same read NXray compares the running
configuration with the one it last knew (the *baseline*), line by line, leaving
out the lines about when it was printed. The baseline is the first
configuration NXray read, and moves on in two ways: when NXray itself changed
the switch (``mark_nxray_change`` is called wherever a change through NXray is
recorded in the Activity log), and when an admin accepts what changed on the
Config page. A difference that neither explains is first only suspected; it
counts as a change made outside NXray when the next read still sees it and
NXray recorded no change of its own since the first read began. That wait
stops NXray from reading the switch between a change it made and the moment it
wrote that change down. The notice shows on the Dashboard (Needs attention) and
on the Config page, with a link to the comparison of the baseline and the
running configuration, and the Alerts page can send it (rule off by default).

A change NXray makes in the same minute as one made outside it is taken as
NXray's own, and a difference found while one is already open stays open until
it is accepted or undone.
"""

from __future__ import annotations

import hashlib
import logging
import sqlite3
from dataclasses import dataclass
from pathlib import Path

import httpx

from app import display_time
from app.config_tools import (
    clean_config,
    config_diff,
    create_backup_checkpoint,
    delete_backup,
    diff_counts,
    list_backups,
    list_checkpoints,
    set_backup_checkpoint,
    store_backup,
)
from app.db import open_db
from app.nxapi import NxapiClient, NxapiError, SwitchTarget

log = logging.getLogger("nxray.config")

# Who a scheduled backup is by, in the Config page's backups table.
SCHEDULED_BY = "NXray (scheduled)"
SCHEDULED_NOTE = "Scheduled backup"

FREQUENCIES = {"off": "Off", "daily": "Every day", "weekly": "Every week"}
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
KEEP_DEFAULT = 14
KEEP_MAX = 100

# The name that stands for the baseline in the Config page's comparison.
KNOWN = "known"

_DAY = 86400
# 1970-01-01, day 0 of the Unix clock, was a Thursday (Monday is 0).
_EPOCH_WEEKDAY = 3


# ---- the schedule ---------------------------------------------------------------


@dataclass(frozen=True)
class Schedule:
    """When a switch's configuration is backed up by itself."""

    frequency: str = "off"
    hour: int = 2
    weekday: int = 0
    keep: int = KEEP_DEFAULT

    @property
    def on(self) -> bool:
        return self.frequency != "off"


def load_schedule(conn: sqlite3.Connection, switch_id: int) -> Schedule:
    """A switch's schedule; off until an admin sets one."""
    row = conn.execute(
        "SELECT frequency, hour, weekday, keep FROM backup_schedule WHERE switch_id = ?",
        (switch_id,),
    ).fetchone()
    if row is None or row["frequency"] not in FREQUENCIES:
        return Schedule()
    return Schedule(row["frequency"], row["hour"], row["weekday"], row["keep"])


def save_schedule(conn: sqlite3.Connection, switch_id: int, schedule: Schedule) -> None:
    """Store a switch's schedule."""
    conn.execute(
        "INSERT INTO backup_schedule (switch_id, frequency, hour, weekday, keep) "
        "VALUES (?, ?, ?, ?, ?) ON CONFLICT (switch_id) DO UPDATE SET "
        "frequency = excluded.frequency, hour = excluded.hour, "
        "weekday = excluded.weekday, keep = excluded.keep",
        (switch_id, schedule.frequency, schedule.hour, schedule.weekday, schedule.keep),
    )
    conn.commit()


def _whole(value: str, name: str, low: int, high: int) -> int:
    text = value.strip()
    if not text.isascii() or not text.isdigit() or not low <= int(text) <= high:
        raise ValueError(f"{name} must be a whole number from {low} to {high}.")
    return int(text)


def parse_schedule(form: dict[str, str]) -> Schedule:
    """The schedule typed on the Config page; ``ValueError`` says what is wrong."""
    frequency = form.get("frequency", "off")
    if frequency not in FREQUENCIES:
        raise ValueError("Choose how often from the list.")
    return Schedule(
        frequency,
        _whole(form.get("hour", "2"), "The hour", 0, 23),
        _whole(form.get("weekday", "0"), "The weekday", 0, 6),
        _whole(form.get("keep", str(KEEP_DEFAULT)), "The number of backups to keep", 1, KEEP_MAX),
    )


def last_slot(schedule: Schedule, now: float) -> float | None:
    """The newest moment up to ``now`` at which the schedule asks for a backup, on the
    clock of the chosen time zone; None when it is off."""
    if not schedule.on:
        return None
    local = display_time.local_seconds(now)
    slot = local - local % _DAY + schedule.hour * 3600
    if schedule.frequency == "weekly":
        today = (int(local // _DAY) + _EPOCH_WEEKDAY) % 7
        slot -= ((today - schedule.weekday) % 7) * _DAY
        if slot > local:
            slot -= 7 * _DAY
    elif slot > local:
        slot -= _DAY
    return display_time.moment_of(slot)


def last_scheduled_backup(conn: sqlite3.Connection, switch_id: int) -> float | None:
    """When the newest scheduled backup of a switch was taken."""
    row = conn.execute(
        "SELECT MAX(created_at) AS at FROM config_backups WHERE switch_id = ? AND created_by = ?",
        (switch_id, SCHEDULED_BY),
    ).fetchone()
    return row["at"] if row else None


def backup_due(conn: sqlite3.Connection, switch_id: int, now: float) -> bool:
    """Whether a scheduled moment has passed with no scheduled backup since."""
    slot = last_slot(load_schedule(conn, switch_id), now)
    if slot is None:
        return False
    last = last_scheduled_backup(conn, switch_id)
    return last is None or last < slot


def hour_words(hour: int) -> str:
    """An hour of the day as the pages write a time: ``02:00`` or ``2:00 AM``."""
    if display_time.clock_format() == "24":
        return f"{hour:02d}:00"
    return f"{hour % 12 or 12}:00 {'AM' if hour < 12 else 'PM'}"


def schedule_words(schedule: Schedule) -> str:
    """The schedule in words, for the Config page and the Activity log."""
    if not schedule.on:
        return "off"
    when = hour_words(schedule.hour)
    if schedule.frequency == "weekly":
        return f"every {WEEKDAYS[schedule.weekday]} at {when}, keeping {schedule.keep}"
    return f"every day at {when}, keeping {schedule.keep}"


def _checkpoint(
    db_path: Path,
    switch_id: int,
    backup_id: int,
    target: SwitchTarget,
    transport: httpx.BaseTransport | None,
) -> None:
    """Make the switch checkpoint of a scheduled backup and note it. When the switch
    refuses, the backup is kept without one (logged): it just cannot be rolled back to."""
    try:
        name = create_backup_checkpoint(target, backup_id, transport)
    except NxapiError as exc:
        log.warning("checkpoint for scheduled backup %d refused: %s", backup_id, exc)
        return
    with open_db(db_path) as conn:
        set_backup_checkpoint(conn, switch_id, backup_id, name)


def prune_scheduled(
    db_path: Path,
    switch_id: int,
    keep: int,
    target: SwitchTarget,
    transport: httpx.BaseTransport | None,
) -> int:
    """Delete the scheduled backups of a switch beyond the newest ``keep``, with their
    checkpoints on the switch. One whose checkpoint the switch will not delete stays, to
    be tried again at the next backup, so no checkpoint is left behind unnoticed.
    Returns how many were deleted."""
    with open_db(db_path) as conn:
        old = [
            backup
            for backup in list_backups(conn, switch_id, limit=10_000)
            if backup.created_by == SCHEDULED_BY
        ][keep:]
    if not old:
        return 0
    on_switch: set[str] = set()
    if any(backup.checkpoint for backup in old):
        try:
            with NxapiClient(target, transport=transport) as client:
                on_switch = set(list_checkpoints(client))
        except NxapiError as exc:
            log.warning("could not list the switch's checkpoints to prune backups: %s", exc)
            return 0
    gone: list[int] = []
    for backup in old:
        if backup.checkpoint in on_switch:
            try:
                with NxapiClient(target, transport=transport) as client:
                    client.delete_checkpoint(backup.checkpoint)
            except NxapiError as exc:
                log.warning("checkpoint %s stays on the switch: %s", backup.checkpoint, exc)
                continue
        gone.append(backup.id)
    with open_db(db_path) as conn:
        for backup_id in gone:
            delete_backup(conn, switch_id, backup_id)
    return len(gone)


def scheduled_backup(
    db_path: Path,
    switch_id: int,
    host: str,
    running: str,
    now: float,
    target: SwitchTarget,
    transport: httpx.BaseTransport | None,
    *,
    checkpoints: bool,
) -> int | None:
    """Take the scheduled backup of a switch when one is due, from the running
    configuration a read just fetched: stored, given a checkpoint when ``checkpoints``
    (the role allows it), and the scheduled backups beyond the newest ``keep`` deleted.
    The backup's number, or None when none was due."""
    with open_db(db_path) as conn:
        if not backup_due(conn, switch_id, now):
            return None
        number = store_backup(
            conn,
            switch_id,
            config=running,
            created_by=SCHEDULED_BY,
            switch=host,
            note=SCHEDULED_NOTE,
            now=now,
        )
        keep = load_schedule(conn, switch_id).keep
    if checkpoints:
        _checkpoint(db_path, switch_id, number, target, transport)
    prune_scheduled(db_path, switch_id, keep, target, transport)
    return number


# ---- the outside-change notice --------------------------------------------------


@dataclass(frozen=True)
class OutsideChange:
    """A change to the switch's configuration made outside NXray: since when, and how many
    lines of the comparison with the configuration NXray knew were removed and added."""

    since: float
    removed: int
    added: int

    @property
    def words(self) -> str:
        def lines(count: int) -> str:
            return f"{count} line{'' if count == 1 else 's'}"

        return (
            f"The switch's configuration was changed outside NXray (first seen "
            f"{display_time.local_time(self.since, seconds=False)}): "
            f"{lines(self.removed)} removed, {lines(self.added)} added."
        )


def _digest(config: str) -> str:
    return hashlib.sha256("\n".join(clean_config(config)).encode()).hexdigest()


def mark_nxray_change(conn: sqlite3.Connection, switch_id: int, now: float) -> None:
    """Note that NXray just changed this switch's configuration, so the difference it
    makes is not an outside change."""
    conn.execute(
        "INSERT INTO config_watch (switch_id, nxray_change_at) VALUES (?, ?) "
        "ON CONFLICT (switch_id) DO UPDATE SET nxray_change_at = excluded.nxray_change_at",
        (switch_id, now),
    )
    conn.commit()


def outside_change(conn: sqlite3.Connection, switch_id: int) -> OutsideChange | None:
    """The change made outside NXray that is open on a switch, if any."""
    row = conn.execute(
        "SELECT outside_since, removed, added FROM config_watch WHERE switch_id = ?",
        (switch_id,),
    ).fetchone()
    if row is None or row["outside_since"] is None:
        return None
    return OutsideChange(row["outside_since"], row["removed"], row["added"])


def known_config(conn: sqlite3.Connection, switch_id: int) -> str | None:
    """The configuration NXray last knew of a switch (the baseline), if it has read one."""
    row = conn.execute(
        "SELECT baseline FROM config_watch WHERE switch_id = ?", (switch_id,)
    ).fetchone()
    return row["baseline"] if row else None


def _set_baseline(conn: sqlite3.Connection, switch_id: int, running: str, now: float) -> None:
    conn.execute(
        "UPDATE config_watch SET baseline = ?, baseline_hash = ?, baseline_at = ?, "
        "suspect_at = NULL, outside_since = NULL, removed = 0, added = 0 WHERE switch_id = ?",
        (running, _digest(running), now, switch_id),
    )


def accept_changes(conn: sqlite3.Connection, switch_id: int, running: str, now: float) -> None:
    """Take the running configuration as the one NXray knows: the notice goes."""
    conn.execute("INSERT OR IGNORE INTO config_watch (switch_id) VALUES (?)", (switch_id,))
    _set_baseline(conn, switch_id, running, now)
    conn.execute("UPDATE config_watch SET checked_at = ? WHERE switch_id = ?", (now, switch_id))
    conn.commit()


def check_running(
    conn: sqlite3.Connection, switch_id: int, running: str, started: float
) -> OutsideChange | None:
    """Compare one read of the running configuration (begun at ``started``) with the one
    NXray knew. The change made outside NXray that is open after it, or None."""
    conn.execute("INSERT OR IGNORE INTO config_watch (switch_id) VALUES (?)", (switch_id,))
    row = conn.execute("SELECT * FROM config_watch WHERE switch_id = ?", (switch_id,)).fetchone()
    found = _compare(conn, switch_id, row, running, started)
    conn.execute("UPDATE config_watch SET checked_at = ? WHERE switch_id = ?", (started, switch_id))
    conn.commit()
    return found


def _compare(
    conn: sqlite3.Connection, switch_id: int, row: sqlite3.Row, running: str, started: float
) -> OutsideChange | None:
    if row["baseline"] is None:
        _set_baseline(conn, switch_id, running, started)
        return None
    if _digest(running) == row["baseline_hash"]:
        conn.execute(
            "UPDATE config_watch SET suspect_at = NULL, outside_since = NULL, "
            "removed = 0, added = 0 WHERE switch_id = ?",
            (switch_id,),
        )
        return None
    if row["outside_since"] is None:
        # Not yet a change made outside NXray: has NXray changed the switch since the read
        # that first saw this difference (for the first, since the read before it)?
        seen = row["suspect_at"] if row["suspect_at"] is not None else row["checked_at"]
        if row["nxray_change_at"] >= seen:
            _set_baseline(conn, switch_id, running, started)
            return None
        if row["suspect_at"] is None:
            conn.execute(
                "UPDATE config_watch SET suspect_at = ? WHERE switch_id = ?", (started, switch_id)
            )
            return None
    since = row["outside_since"] if row["outside_since"] is not None else row["suspect_at"]
    removed, added = diff_counts(config_diff(row["baseline"], running))
    conn.execute(
        "UPDATE config_watch SET outside_since = ?, removed = ?, added = ? WHERE switch_id = ?",
        (since, removed, added, switch_id),
    )
    return OutsideChange(since, removed, added)
