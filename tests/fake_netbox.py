"""A pretend NetBox for tests, served through httpx.MockTransport.

It keeps objects in memory the way NetBox's REST API shapes them: a related object is a
nested ``{"id": ...}``, a choice is ``{"value": ...}``, a list answer is ``{"count",
"results"}`` and a bulk request is a list. Only what the NetBox sync uses is here. Every
request is kept in ``requests``, so a test can say what was written and that nothing was
deleted.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx

TOKEN = "0123456789abcdef0123456789abcdef01234567"

# Fields that hold another object (shown as ``{"id": n}``), a list of them, or a choice.
RELATIONS = {
    "device",
    "site",
    "vrf",
    "untagged_vlan",
    "lag",
    "manufacturer",
    "device_type",
    "role",
    "device_role",
}
RELATION_LISTS = {"tagged_vlans"}
CHOICES = {"mode", "type", "status", "role_choice"}

# What NetBox fills in for a field nobody gave, as it shows it.
DEFAULTS: dict[str, dict[str, Any]] = {
    "/dcim/interfaces/": {
        "description": "",
        "enabled": True,
        "mtu": None,
        "speed": None,
        "mode": None,
        "vrf": None,
        "lag": None,
        "untagged_vlan": None,
        "tagged_vlans": [],
    },
    "/dcim/inventory-items/": {"part_id": "", "serial": "", "description": ""},
    "/dcim/devices/": {"serial": ""},
    "/ipam/ip-addresses/": {"vrf": None, "assigned_object_id": None},
}

COLLECTIONS = (
    "/dcim/devices/",
    "/dcim/interfaces/",
    "/dcim/inventory-items/",
    "/dcim/manufacturers/",
    "/dcim/device-types/",
    "/dcim/sites/",
    "/dcim/device-roles/",
    "/ipam/vlans/",
    "/ipam/vrfs/",
    "/ipam/ip-addresses/",
)


def _shape(body: dict[str, Any]) -> dict[str, Any]:
    shaped: dict[str, Any] = {}
    for key, value in body.items():
        if key in RELATIONS and isinstance(value, int):
            shaped[key] = {"id": value}
        elif key in RELATION_LISTS:
            shaped[key] = [{"id": v} for v in value]
        elif key in CHOICES and isinstance(value, str):
            shaped[key] = {"value": value, "label": value}
        else:
            shaped[key] = value
    return shaped


def _plain(value: Any) -> Any:
    if isinstance(value, dict) and "id" in value:
        return value["id"]
    if isinstance(value, dict) and "value" in value:
        return value["value"]
    return value


@dataclass
class FakeNetBox:
    version: str = "4.2.5"
    token: str = TOKEN
    reachable: bool = True
    # Refuse writes to these paths with HTTP 403.
    refuse_writes: set[str] = field(default_factory=set)
    objects: dict[str, list[dict[str, Any]]] = field(
        default_factory=lambda: {path: [] for path in COLLECTIONS}
    )
    requests: list[tuple[str, str, Any]] = field(default_factory=list)
    next_id: int = 1000

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    # -- what a test reads back --------------------------------------------------------

    def writes(self) -> list[tuple[str, str, Any]]:
        """The requests that changed something."""
        return [r for r in self.requests if r[0] != "GET"]

    def find(self, path: str, **match: Any) -> list[dict[str, Any]]:
        return [
            o
            for o in self.objects[path]
            if all(_plain(o.get(key)) == value for key, value in match.items())
        ]

    def add(self, path: str, **body: Any) -> dict[str, Any]:
        """Put an object in NetBox as a person would have, and return it."""
        made = {"id": self.next_id, **_shape({**DEFAULTS.get(path, {}), **body})}
        self.next_id += 1
        self.objects[path].append(made)
        return made

    # -- the API -----------------------------------------------------------------------

    def handle(self, request: httpx.Request) -> httpx.Response:
        if not self.reachable:
            raise httpx.ConnectError("connection refused", request=request)
        parts = urlsplit(str(request.url))
        path = parts.path.removeprefix("/api") if parts.path.startswith("/api") else parts.path
        body: Any = json.loads(request.content) if request.content else None
        self.requests.append((request.method, path, body))
        if request.headers.get("authorization") not in (
            f"Token {self.token}",
            f"Bearer {self.token}",
        ):
            return httpx.Response(403, json={"detail": "Invalid token"})
        if path == "/status/":
            return httpx.Response(200, json={"netbox-version": self.version})
        if path not in self.objects:
            return httpx.Response(404, text="Not found")
        if request.method == "GET":
            return self._list(path, parse_qs(parts.query))
        if path in self.refuse_writes:
            return httpx.Response(
                403, json={"detail": "You do not have permission to perform this action."}
            )
        items = body if isinstance(body, list) else [body]
        if request.method == "POST":
            return httpx.Response(201, json=self._post(path, items, isinstance(body, list)))
        if request.method == "PATCH":
            return httpx.Response(200, json=self._patch(path, items))
        return httpx.Response(405, json={"detail": "Method not allowed"})

    def _list(self, path: str, query: dict[str, list[str]]) -> httpx.Response:
        limit = int(query.pop("limit", ["50"])[0])
        offset = int(query.pop("offset", ["0"])[0])
        matched = [o for o in self.objects[path] if self._matches(o, query)]
        return httpx.Response(
            200,
            json={
                "count": len(matched),
                "results": matched[offset : offset + limit],
            },
        )

    def _matches(self, item: dict[str, Any], query: dict[str, list[str]]) -> bool:
        for key, values in query.items():
            wanted = values[0]
            if key == "device_id" and "assigned_object_id" in item:
                # An address is "on" a device through the interface it is assigned to.
                interface = next(
                    (
                        i
                        for i in self.objects["/dcim/interfaces/"]
                        if i["id"] == item["assigned_object_id"]
                    ),
                    None,
                )
                if interface is None or str(_plain(interface.get("device"))) != wanted:
                    return False
            elif key.endswith("__ie"):
                if str(item.get(key[:-4], "")).lower() != wanted.lower():
                    return False
            elif key.endswith("_id"):
                if str(_plain(item.get(key[:-3]))) != wanted:
                    return False
            elif str(_plain(item.get(key))) != wanted:
                return False
        return True

    def _post(self, path: str, items: list[dict[str, Any]], bulk: bool) -> Any:
        made = []
        for item in items:
            record = {"id": self.next_id, **_shape({**DEFAULTS.get(path, {}), **item})}
            self.next_id += 1
            self.objects[path].append(record)
            made.append(record)
        return made if bulk else made[0]

    def _patch(self, path: str, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        changed = []
        for item in items:
            record = next(o for o in self.objects[path] if o["id"] == item["id"])
            record.update(_shape({k: v for k, v in item.items() if k != "id"}))
            changed.append(record)
        return changed
