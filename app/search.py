"""The top bar's search box (#191): find a page, a setting or a switch command by word.

``entries`` gathers what can be found: the pages of the menu (``app/navigation.py``), NXray's
own settings, and every setting the pages built from ``app/protocols.py`` offer (its label,
its help and the words of the line it sends). ``find`` answers a query from them. The
switch commands are found by the Commands page's own search (``app/show_commands.py``),
which the search page asks for admins.

Matching is on whole words typed in any order and any case, any part of a word, with ``-`` and
``_`` read as a space, so ``storm control`` finds ``storm-control``.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from app.navigation import NAV
from app.protocols import Protocol

# Pages and settings found per search; the page says how many more there were.
PAGE_LIMIT = 20
SETTING_LIMIT = 40
# Longest query the box takes.
MAX_QUERY = 60

_NOT_A_WORD = re.compile(r"[^a-z0-9]+")
_PLACEHOLDER = re.compile(r"\{[^}]*\}")

# NXray's own settings, which are not on a page of settings built from a protocol:
# (what it is, where, words that find it).
NXRAY_SETTINGS = (
    ("Time zone and clock (12-hour or 24-hour)", "/settings#time-zone", "timezone"),
    (
        "Messages from the switch: syslog and SNMP trap receiver",
        "/settings#messages",
        "syslog snmp trap listener port community",
    ),
    (
        "NetBox: copy the switch's interfaces, VLANs and addresses into NetBox",
        "/settings#netbox",
        "netbox sync inventory dcim ipam api token",
    ),
    ("HTTPS and the certificate", "/settings#https", "tls ssl certificate upload"),
    (
        "Updates: check for a newer NXray, include beta versions",
        "/settings#updates",
        "upgrade version release beta",
    ),
    ("Change your password", "/account", "account sign in login"),
    ("API tokens", "/account", "api token bearer prometheus"),
    ("Two-factor sign-in", "/account", "2fa totp authenticator backup codes"),
)


@dataclass(frozen=True)
class Entry:
    """One thing that can be found: what to show, where it is, and the words that find it."""

    kind: str  # "page" or "setting"
    title: str
    where: str
    url: str
    words: str  # normalised, everything that finds it
    title_words: str  # normalised, the title alone
    admin_only: bool = False  # a menu page only admins see


@dataclass(frozen=True)
class Hit:
    """One line of an answer."""

    title: str
    where: str
    url: str


def normalise(text: str) -> str:
    """Lower case, with everything but letters and digits read as one space."""
    return _NOT_A_WORD.sub(" ", text.lower()).strip()


def _entry(
    kind: str, title: str, where: str, url: str, extra: str = "", admin_only: bool = False
) -> Entry:
    return Entry(
        kind, title, where, url, normalise(f"{title} {where} {extra}"), normalise(title), admin_only
    )


def page_entries() -> list[Entry]:
    """The pages of the menu, with the address as extra words (``/system-settings``)."""
    return [
        _entry("page", item.words, item.group, item.url, item.url, item.admin_only) for item in NAV
    ] + [_entry("setting", title, "NXray", url, extra) for title, url, extra in NXRAY_SETTINGS]


def setting_entries(pages: Iterable[tuple[Protocol, str]]) -> list[Entry]:
    """Every setting form of the given pages (``Protocol`` and the page's address): found by
    its label, its group, its help and the words of the line it sends, and linked to the
    section of the scope that holds it."""
    found: dict[tuple[str, str, str], Entry] = {}
    for proto, url in pages:
        for scope in proto.scopes:
            for setting in scope.settings:
                if not setting.shown:
                    continue
                where = f"{proto.name}, {scope.label}"
                link = f"{url}#{scope.key}"
                key = (setting.label, where, link)
                if key in found:
                    continue
                line = _PLACEHOLDER.sub(" ", setting.line)
                extra = f"{setting.group} {setting.help} {line}"
                found[key] = _entry("setting", setting.label, where, link, extra)
    return list(found.values())


def find(entries: Iterable[Entry], query: str, kind: str, limit: int) -> tuple[list[Hit], int]:
    """The ``limit`` best entries of ``kind`` that hold every word of ``query``, and how many
    matched in all. Best first: the whole query in the title, every word in the title, the
    whole query anywhere, the words anywhere; then the shorter title."""
    words = normalise(query[:MAX_QUERY]).split()
    if not words:
        return [], 0
    phrase = " ".join(words)
    ranked: list[tuple[int, int, str, Entry]] = []
    for entry in entries:
        if entry.kind != kind or not all(word in entry.words for word in words):
            continue
        if phrase in entry.title_words:
            rank = 0
        elif all(word in entry.title_words for word in words):
            rank = 1
        elif phrase in entry.words:
            rank = 2
        else:
            rank = 3
        ranked.append((rank, len(entry.title), entry.title, entry))
    ranked.sort(key=lambda item: item[:3])
    return [Hit(e.title, e.where, e.url) for *_rest, e in ranked[:limit]], len(ranked)
