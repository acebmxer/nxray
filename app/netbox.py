"""NetBox: the settings an admin gives NXray and the small client that reads and writes it (#198).

NXray can copy what it reads from a switch into NetBox (``app/netbox_sync.py``). This module
is the part that talks to NetBox and knows nothing about switches:

- **The settings**, one row (``netbox_settings``): the address of NetBox, an API token
  (AES-GCM encrypted like the SNMP trap community, never shown again), whether to check
  NetBox's certificate, whether a device NetBox does not have yet is made (with the site and
  role named here) and how often the sync runs by itself.
- **``NetBoxClient``**: GET, bulk POST and bulk PATCH on NetBox's REST API, nothing else.
  There is no DELETE: NXray adds and updates in NetBox, it never removes anything there.
  Every failure is a ``NetBoxError`` with a sentence an admin can act on; the token is never
  in one.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpx

from app import __version__
from app.crypto import DecryptionError, decrypt, encrypt

FREQUENCIES = {"off": "Only when I press Sync now", "hourly": "Every hour", "daily": "Every day"}
FREQUENCY_SECONDS = {"off": 0, "hourly": 3600, "daily": 86400}

# NetBox's API answers this many objects a page; a request for more is cut to its own limit.
PAGE_SIZE = 500
# Objects sent in one bulk request, so a big switch never makes one huge body.
BATCH = 100
REQUEST_TIMEOUT = 30.0
URL_MAX = 2000
TOKEN_MAX = 255
NAME_MAX = 100
_PRINTABLE = re.compile(r"[\x21-\x7e]+")
# How much of NetBox's own explanation of a refusal is shown.
DETAIL_MAX = 300


class NetBoxSettingsError(ValueError):
    """The NetBox settings form holds something that cannot be kept."""


class NetBoxError(RuntimeError):
    """NetBox could not be reached, refused the request or answered something unexpected."""


@dataclass(frozen=True)
class NetBoxSettings:
    """What the Settings page keeps about NetBox. The token itself is never in here."""

    url: str = ""
    has_token: bool = False
    verify_tls: bool = True
    create_devices: bool = False
    site: str = ""
    role: str = ""
    frequency: str = "off"

    @property
    def configured(self) -> bool:
        """Whether there is an address and a token, so a sync can be tried."""
        return bool(self.url and self.has_token)

    @property
    def interval(self) -> int:
        """Seconds between automatic syncs; 0 when it only runs on request."""
        return FREQUENCY_SECONDS.get(self.frequency, 0)


def load_netbox_settings(conn: sqlite3.Connection) -> NetBoxSettings:
    """The saved NetBox settings; everything off until an admin fills them in."""
    row = conn.execute("SELECT * FROM netbox_settings WHERE id = 1").fetchone()
    if row is None:
        return NetBoxSettings()
    return NetBoxSettings(
        url=row["url"],
        has_token=bool(row["token_encrypted"]),
        verify_tls=bool(row["verify_tls"]),
        create_devices=bool(row["create_devices"]),
        site=row["site"],
        role=row["role"],
        frequency=row["frequency"] if row["frequency"] in FREQUENCIES else "off",
    )


def netbox_token(conn: sqlite3.Connection, secret_key: str) -> str:
    """The API token, decrypted; "" when there is none or the secret key has changed."""
    row = conn.execute("SELECT token_encrypted FROM netbox_settings WHERE id = 1").fetchone()
    if row is None or not row["token_encrypted"]:
        return ""
    try:
        return decrypt(row["token_encrypted"], secret_key)
    except DecryptionError:
        return ""


def clean_url(text: str) -> str:
    """NetBox's address as it is kept: ``https://netbox.example.com``, with no trailing slash
    and without the ``/api`` some people paste. Raises ``NetBoxSettingsError``."""
    url = text.strip()
    if not url or len(url) > URL_MAX or any(c.isspace() or ord(c) < 32 for c in url):
        raise NetBoxSettingsError(
            "Give NetBox's address without spaces, such as https://netbox.example.com."
        )
    try:
        parts = urlsplit(url)
        parts.port  # noqa: B018 - raises for a port that is not a number
    except ValueError as exc:
        raise NetBoxSettingsError("That NetBox address cannot be read.") from exc
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise NetBoxSettingsError(
            "The NetBox address must start with https:// (or http://) and name a host."
        )
    if parts.username or parts.password:
        raise NetBoxSettingsError(
            "Leave the user name and password out of the address: NetBox takes an API token."
        )
    if parts.query or parts.fragment:
        raise NetBoxSettingsError("The NetBox address has no ? or # part.")
    path = parts.path.rstrip("/")
    if path.endswith("/api"):
        path = path[: -len("/api")]
    return f"{parts.scheme}://{parts.netloc}{path}"


def _name(text: str, what: str) -> str:
    name = " ".join(text.split())
    if len(name) > NAME_MAX:
        raise NetBoxSettingsError(f"The {what} is at most {NAME_MAX} characters.")
    return name


def save_netbox_settings(
    conn: sqlite3.Connection, secret_key: str, form: dict[str, str]
) -> NetBoxSettings:
    """Check the Settings page's form and keep it. A token left empty keeps the one there is;
    an empty address turns the sync off and forgets the token. Raises ``NetBoxSettingsError``
    with nothing stored."""
    if not form.get("url", "").strip():
        conn.execute(
            "UPDATE netbox_settings SET url = '', token_encrypted = '', verify_tls = 1, "
            "create_devices = 0, site = '', role = '', frequency = 'off' WHERE id = 1"
        )
        conn.commit()
        return load_netbox_settings(conn)
    url = clean_url(form["url"])
    row = conn.execute("SELECT token_encrypted FROM netbox_settings WHERE id = 1").fetchone()
    stored = row["token_encrypted"] if row else ""
    typed = form.get("token", "").strip()
    if typed:
        if len(typed) > TOKEN_MAX or not _PRINTABLE.fullmatch(typed):
            raise NetBoxSettingsError("The API token is up to 255 characters, with no spaces.")
        stored = encrypt(typed, secret_key)
    if not stored:
        raise NetBoxSettingsError(
            "Paste an API token. NetBox makes them under its user menu, API Tokens."
        )
    create = form.get("create_devices") == "on"
    site = _name(form.get("site", ""), "site")
    role = _name(form.get("role", ""), "device role")
    if create and not (site and role):
        raise NetBoxSettingsError(
            "To make a device that is missing, name the site and the device role it gets."
        )
    frequency = form.get("frequency", "off")
    if frequency not in FREQUENCIES:
        raise NetBoxSettingsError("Choose how often to sync from the list.")
    conn.execute(
        "UPDATE netbox_settings SET url = ?, token_encrypted = ?, verify_tls = ?, "
        "create_devices = ?, site = ?, role = ?, frequency = ? WHERE id = 1",
        (url, stored, int(form.get("verify_tls") == "on"), int(create), site, role, frequency),
    )
    conn.commit()
    return load_netbox_settings(conn)


def slugify(text: str) -> str:
    """A NetBox slug for a name: lower case letters, digits, hyphens and underscores."""
    slug = re.sub(r"[^a-z0-9_]+", "-", text.strip().lower()).strip("-")
    return slug[:50] or "item"


def _detail(response: httpx.Response) -> str:
    """What NetBox says is wrong with a request, in a line (its errors are JSON: a
    ``detail``, or a list for each field, or for a bulk request a list of those)."""
    try:
        data = response.json()
    except ValueError:
        return ""

    def flat(value: Any, label: str = "") -> list[str]:
        if isinstance(value, dict):
            return [
                line
                for key, item in value.items()
                for line in flat(item, str(key) if key != "detail" else "")
            ]
        if isinstance(value, list):
            return [line for item in value for line in flat(item, label)]
        text = " ".join(str(value).split())
        return [f"{label}: {text}" if label else text] if text else []

    return "; ".join(dict.fromkeys(flat(data)))[:DETAIL_MAX]


class NetBoxClient:
    """NetBox's REST API, as far as the sync needs it: read, make and change; never delete.

    Use it in a ``with`` block. ``transport`` is for tests (an ``httpx.MockTransport``)."""

    def __init__(
        self,
        url: str,
        token: str,
        *,
        verify: bool = True,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._base = url.rstrip("/")
        # NetBox 4.5's own tokens ("nbt_<key>.<token>") are a bearer token; older ones are
        # sent as "Token <value>".
        scheme = "Bearer" if token.startswith("nbt_") else "Token"
        self._http = httpx.Client(
            transport=transport,
            verify=verify,
            timeout=REQUEST_TIMEOUT,
            follow_redirects=False,
            headers={
                "Authorization": f"{scheme} {token}",
                "Accept": "application/json",
                "User-Agent": f"NXray/{__version__}",
            },
        )

    def __enter__(self) -> NetBoxClient:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self._http.close()

    def _request(
        self, method: str, path: str, *, params: dict[str, Any] | None = None, body: Any = None
    ) -> Any:
        url = f"{self._base}/api{path}"
        try:
            response = self._http.request(method, url, params=params, json=body)
        except httpx.HTTPError as exc:
            raise NetBoxError(f"Cannot reach NetBox at {self._base}: {_reach(exc)}") from None
        status = response.status_code
        if 300 <= status < 400:
            where = response.headers.get("location", "")
            raise NetBoxError(
                f"NetBox answered with a redirect{' to ' + where if where else ''}. "
                "Use that address in the NetBox address."
            )
        if status in (401, 403):
            detail = _detail(response)
            raise NetBoxError(
                f"NetBox refused the API token (HTTP {status}"
                f"{': ' + detail if detail else ''}). It needs permission to read and "
                "write what is synced."
            )
        if status == 404:
            raise NetBoxError(
                f"NetBox has nothing at {path} (HTTP 404). Check the NetBox address: it is "
                "where NetBox itself is served, without /api."
            )
        if not 200 <= status < 300:
            detail = _detail(response)
            raise NetBoxError(f"NetBox answered HTTP {status}{': ' + detail if detail else ''}.")
        try:
            return response.json()
        except ValueError:
            raise NetBoxError(
                "That address did not answer like NetBox (it sent no JSON). Check the NetBox "
                "address."
            ) from None

    def version(self) -> str:
        """NetBox's version, from ``/api/status/``."""
        body = self._request("GET", "/status/")
        if not isinstance(body, dict):
            raise NetBoxError("That address did not answer like NetBox.")
        return str(body.get("netbox-version") or "")

    def get_all(self, path: str, **params: Any) -> list[dict[str, Any]]:
        """Every object at ``path`` that matches the filters, page by page."""
        found: list[dict[str, Any]] = []
        while True:
            body = self._request(
                "GET", path, params={**params, "limit": PAGE_SIZE, "offset": len(found)}
            )
            results = body.get("results") if isinstance(body, dict) else None
            if not isinstance(results, list):
                raise NetBoxError(f"NetBox answered {path} in a shape NXray does not know.")
            found.extend(item for item in results if isinstance(item, dict))
            if not results or len(found) >= int(body.get("count") or 0):
                return found

    def peek(self, path: str) -> None:
        """One small read at ``path``, to learn that the token may read it."""
        self._request("GET", path, params={"limit": 1})

    def create(self, path: str, items: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        """Make objects, in bulk; what NetBox made, in the order given."""
        return self._bulk("POST", path, items)

    def update(self, path: str, items: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        """Change objects, in bulk. Each item holds the object's ``id`` and only what changes."""
        return self._bulk("PATCH", path, items)

    def _bulk(
        self, method: str, path: str, items: Sequence[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        made: list[dict[str, Any]] = []
        for start in range(0, len(items), BATCH):
            body = self._request(method, path, body=list(items[start : start + BATCH]))
            made.extend(body if isinstance(body, list) else [body])
        return made

    def make_one(self, path: str, item: dict[str, Any]) -> dict[str, Any]:
        """Make one object and return it."""
        made = self._bulk("POST", path, [item])
        if not made:
            raise NetBoxError(f"NetBox made nothing at {path}.")
        return made[0]


def _reach(exc: httpx.HTTPError) -> str:
    """Why a request never got an answer, in words (no URL or header in it)."""
    text = " ".join(str(exc).split())
    lowered = text.lower()
    if "certificate" in lowered or "ssl" in lowered:
        return (
            "its certificate could not be checked (" + text[:120] + "). Untick Check NetBox's "
            "certificate if it uses one of your own."
        )
    if isinstance(exc, httpx.TimeoutException):
        return "it did not answer in time."
    return (text[:150] or type(exc).__name__) + "."


def check_connection(client: NetBoxClient) -> str:
    """Prove the address and token work: NetBox's version, and one read the token must be
    allowed to do. Returns the sentence the Settings page shows; raises ``NetBoxError``."""
    version = client.version()
    client.peek("/dcim/devices/")
    return f"Connected to NetBox {version}." if version else "Connected to NetBox."
