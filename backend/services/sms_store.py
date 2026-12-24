"""Private, single-host SMS state, shared by all local Flask workers.

No numbers, message bodies, emails or credentials are stored here. Only the
operator CLI creates the store. A missing store cannot silently reset limits.
"""

from contextlib import closing, contextmanager
import hashlib
import hmac
import os
from pathlib import Path
import secrets
import sqlite3
import time


def path():
    default = Path(__file__).resolve().parents[1] / "instance" / "sms.sqlite3"
    return Path(os.environ.get("SMS_STORE") or default).resolve()


def phone_tag(number):
    key = os.environ["SECRET_KEY"].encode()
    if len(key) < 32:
        raise ValueError("Missing signing key")
    return hmac.new(
        key, b"foodexpress-sms-v1:" + number.encode("ascii"), hashlib.sha256
    ).hexdigest()


@contextmanager
def connection(*, create=False):
    filename = path()
    if create:
        filename.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    mode = "rwc" if create else "rw"
    with closing(
        sqlite3.connect(f"{filename.as_uri()}?mode={mode}", uri=True, timeout=0.5)
    ) as store:
        with store:
            yield store


def verify(owner, number):
    """Record independent proof of ownership. Reverification invalidates old consents."""
    with connection(create=True) as store:
        store.executescript("""
            CREATE TABLE IF NOT EXISTS verified (
                owner TEXT PRIMARY KEY, recipient TEXT UNIQUE NOT NULL,
                grant_id TEXT NOT NULL UNIQUE, expires INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS consent (
                order_id TEXT PRIMARY KEY, owner TEXT NOT NULL, grant_id TEXT NOT NULL,
                opted_in INTEGER NOT NULL, stopped INTEGER
            );
            CREATE TABLE IF NOT EXISTS attempts (
                order_id TEXT NOT NULL, event TEXT NOT NULL, owner TEXT NOT NULL,
                recipient TEXT NOT NULL, claimed INTEGER NOT NULL,
                PRIMARY KEY(order_id, event)
            );
            CREATE INDEX IF NOT EXISTS recent ON attempts(claimed);
        """)
        store.execute(
            "INSERT OR REPLACE INTO verified VALUES (?, ?, ?, ?)",
            (
                owner,
                phone_tag(number),
                secrets.token_hex(16),
                int(time.time()) + 90 * 86400,
            ),
        )


def revoke(owner):
    with connection() as store:
        store.execute("DELETE FROM verified WHERE owner = ?", (owner,))


def eligible(owner, number):
    if not path().is_file():
        return False
    with connection() as store:
        return (
            store.execute(
                "SELECT 1 FROM verified WHERE owner=? AND recipient=? AND expires>?",
                (owner, phone_tag(number), int(time.time())),
            ).fetchone()
            is not None
        )


def enroll(oid, owner, number):
    with connection() as store:
        now = int(time.time())
        # A replay can neither change a recipient nor restore a stopped order.
        return (
            store.execute(
                """INSERT OR IGNORE INTO consent(order_id, owner, grant_id, opted_in)
               SELECT ?, owner, grant_id, ? FROM verified
               WHERE owner=? AND recipient=? AND expires>?""",
                (oid, now, owner, phone_tag(number), now),
            ).rowcount
            == 1
        )


def active(oid, owner):
    if not path().is_file():
        return False
    with connection() as store:
        return (
            store.execute(
                """SELECT 1 FROM consent JOIN verified USING (owner, grant_id)
               WHERE order_id=? AND owner=? AND stopped IS NULL AND expires>?""",
                (oid, owner, int(time.time())),
            ).fetchone()
            is not None
        )


def stop(oid, owner):
    with connection() as store:
        store.execute(
            """UPDATE consent SET stopped=? WHERE order_id=? AND owner=? AND stopped IS NULL""",
            (int(time.time()), oid, owner),
        )


def claim(oid, owner, number, event):
    """Reserve once before contacting SNS, even if its response is lost."""
    with connection() as store:
        store.execute("BEGIN IMMEDIATE")
        now = int(time.time())
        recipient = phone_tag(number)
        if not store.execute(
            """SELECT 1 FROM consent JOIN verified USING (owner, grant_id)
               WHERE order_id=? AND owner=? AND recipient=? AND stopped IS NULL AND expires>?""",
            (oid, owner, recipient, now),
        ).fetchone():
            return False
        per_owner, per_number, hourly, daily = store.execute(
            """SELECT count(CASE WHEN owner=? AND claimed>? THEN 1 END),
                      count(CASE WHEN recipient=? AND claimed>? THEN 1 END),
                      count(CASE WHEN claimed>? THEN 1 END), count(*)
               FROM attempts WHERE claimed>?""",
            (owner, now - 3600, recipient, now - 3600, now - 3600, now - 86400),
        ).fetchone()
        if max(per_owner, per_number) >= 8 or hourly >= 60 or daily >= 200:
            return False
        return (
            store.execute(
                "INSERT OR IGNORE INTO attempts VALUES (?, ?, ?, ?, ?)",
                (oid, event, owner, recipient, now),
            ).rowcount
            == 1
        )
