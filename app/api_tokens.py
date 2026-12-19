"""API tokens: a way for a script, Prometheus or Grafana to read NXray's figures.

An account makes tokens for itself on the Account page. A token is shown once, when it
is made, and only its SHA-256 is stored (a token is 256 random bits, so a plain hash is
enough; a password hash would only slow every request). It is sent as
``Authorization: Bearer <token>`` and opens the read-only pages of ``app/routes/api.py``
and nothing else: no page, no form, no change to the switch, whatever the role of the
account that made it. It stops working with its account (deleted, or disabled), and the
owner or an admin can revoke it at any time.
"""

from __future__ import annotations

import hashlib
import secrets
import sqlite3
import time
from dataclasses import dataclass

from app.users import User, get_user_by_id

TOKEN_PREFIX = "nxr_"
# The most tokens one account may have.
MAX_TOKENS = 10
NAME_MAX = 40
# A use is written to the database at most this often, so a scrape every few seconds
# does not write every time.
_USED_EVERY_SECONDS = 60


class TokenError(ValueError):
    """A token could not be made. The message is shown on the page."""


@dataclass(frozen=True)
class ApiToken:
    id: int
    user_id: int
    name: str
    hint: str  # the last four characters of the token
    created_at: float
    last_used_at: float | None


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _row_to_token(row: sqlite3.Row) -> ApiToken:
    return ApiToken(
        id=int(row["id"]),
        user_id=int(row["user_id"]),
        name=row["name"],
        hint=row["hint"],
        created_at=float(row["created_at"]),
        last_used_at=None if row["last_used_at"] is None else float(row["last_used_at"]),
    )


def check_token_name(name: str) -> str:
    """The name for a token, or a TokenError saying what is wrong with it."""
    name = " ".join(name.split())
    if not name:
        raise TokenError("Give the token a name, such as the program that will use it.")
    if len(name) > NAME_MAX:
        raise TokenError(f"The name can be at most {NAME_MAX} characters.")
    if not name.isprintable():
        raise TokenError("The name has a character that cannot be shown.")
    return name


def create_token(
    conn: sqlite3.Connection, user_id: int, name: str, now: float | None = None
) -> tuple[str, ApiToken]:
    """Make a token for an account: the token itself, which is never available again,
    and its stored record."""
    name = check_token_name(name)
    count = conn.execute("SELECT COUNT(*) FROM api_tokens WHERE user_id = ?", (user_id,))
    if count.fetchone()[0] >= MAX_TOKENS:
        raise TokenError(f"An account can have {MAX_TOKENS} tokens. Revoke one first.")
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    cursor = conn.execute(
        "INSERT INTO api_tokens (user_id, name, token_hash, hint, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (user_id, name, _hash(token), token[-4:], time.time() if now is None else now),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM api_tokens WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return token, _row_to_token(row)


def list_tokens(conn: sqlite3.Connection, user_id: int) -> list[ApiToken]:
    """An account's tokens, oldest first."""
    rows = conn.execute("SELECT * FROM api_tokens WHERE user_id = ? ORDER BY id", (user_id,))
    return [_row_to_token(row) for row in rows]


def revoke_token(conn: sqlite3.Connection, user_id: int, token_id: int) -> ApiToken | None:
    """Delete one of an account's tokens; it, or None when the account has no such token."""
    row = conn.execute(
        "SELECT * FROM api_tokens WHERE id = ? AND user_id = ?", (token_id, user_id)
    ).fetchone()
    if row is None:
        return None
    conn.execute("DELETE FROM api_tokens WHERE id = ?", (token_id,))
    conn.commit()
    return _row_to_token(row)


def bearer_token(header: str | None) -> str | None:
    """The token in an ``Authorization: Bearer <token>`` header; None for anything else."""
    if not header:
        return None
    scheme, _, value = header.partition(" ")
    value = value.strip()
    return value if scheme.lower() == "bearer" and value.startswith(TOKEN_PREFIX) else None


def account_for_token(
    conn: sqlite3.Connection, token: str, now: float | None = None
) -> User | None:
    """The account a token belongs to; None for an unknown token or a disabled account.
    Notes the use (``last_used_at``)."""
    row = conn.execute(
        "SELECT id, user_id, last_used_at FROM api_tokens WHERE token_hash = ?", (_hash(token),)
    ).fetchone()
    if row is None:
        return None
    user = get_user_by_id(conn, int(row["user_id"]))
    if user is None or user.disabled:
        return None
    moment = time.time() if now is None else now
    if row["last_used_at"] is None or moment - row["last_used_at"] >= _USED_EVERY_SECONDS:
        conn.execute("UPDATE api_tokens SET last_used_at = ? WHERE id = ?", (moment, row["id"]))
        conn.commit()
    return user
