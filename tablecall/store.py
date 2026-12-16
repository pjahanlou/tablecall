"""One small persistent volume. All user-provided content and provider identifiers are encrypted."""

from __future__ import annotations

import base64
import contextlib
import csv
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
import unicodedata
from pathlib import Path
from zoneinfo import ZoneInfo

from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parent.parent
SF = ZoneInfo("America/Los_Angeles")
DAY = 86400
TTL = 7 * DAY
ACTIVE = ("queued", "dialing", "ringing", "talking")
DONE = ("answered", "inconclusive", "unanswered", "declined", "failed", "cancelled", "withdrawn")
ALLERGENS = (
    "Peanuts",
    "Tree nuts",
    "Milk",
    "Eggs",
    "Wheat",
    "Soy",
    "Sesame",
    "Fish",
    "Shellfish",
    "Gluten",
    "Almonds",
    "Cashews",
    "Walnuts",
    "Pistachios",
    "Hazelnuts",
    "Pecans",
    "Pine nuts",
    "Macadamias",
    "Brazil nuts",
    "Coconut",
    "Mustard",
    "Lupin",
    "Sulphites",
    "Garlic",
    "Onion",
    "Corn",
    "Sunflower seeds",
    "Chickpeas",
    "Lentils",
    "Oats",
    "Buckwheat",
    "Avocado",
    "Banana",
    "Kiwi",
    "Mushrooms",
    "Strawberries",
    "Shrimp",
    "Crab",
    "Lobster",
    "Mollusks",
)
TOPICS = ("ingredients", "accommodations", "cross_contact", "fryer", "labels")


def slug(v):
    return re.sub(
        "[^a-z0-9]+", "-", unicodedata.normalize("NFKD", v).encode("ascii", "ignore").decode().lower()
    ).strip("-")


def directory():
    with (ROOT / "tablecall/places.csv").open() as f:
        return {slug(p["area"] + " " + p["name"]): p for p in csv.DictReader(f)}


PLACES = directory()

SCHEMA = """
CREATE TABLE IF NOT EXISTS restaurants(
 place TEXT PRIMARY KEY, number TEXT UNIQUE NOT NULL, source TEXT NOT NULL, permission TEXT NOT NULL,
 verified INTEGER NOT NULL, expires INTEGER NOT NULL, opens INTEGER NOT NULL, closes INTEGER NOT NULL,
 days TEXT NOT NULL, optout INTEGER DEFAULT 0, dishes TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS invitations(
 id TEXT PRIMARY KEY, proof TEXT UNIQUE NOT NULL, place TEXT NOT NULL, phone_hash TEXT NOT NULL,
 created INTEGER NOT NULL, expires INTEGER NOT NULL, state TEXT NOT NULL, replied INTEGER, payload BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS suppressed(key TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS requests(
 id TEXT PRIMARY KEY, owner TEXT NOT NULL, place TEXT NOT NULL, status TEXT NOT NULL, created INTEGER NOT NULL,
 changed INTEGER NOT NULL, due INTEGER NOT NULL, payload BLOB NOT NULL, confirmation TEXT UNIQUE NOT NULL,
 accessed INTEGER, campaign TEXT);
CREATE INDEX IF NOT EXISTS users ON requests(owner);
CREATE TABLE IF NOT EXISTS attempts(id TEXT PRIMARY KEY, created INTEGER, place TEXT, number_hash TEXT,
 cost TEXT, currency TEXT, seconds INTEGER);
CREATE TABLE IF NOT EXISTS throttles(key TEXT PRIMARY KEY, n INTEGER NOT NULL, expire INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS events(code TEXT NOT NULL, kind TEXT NOT NULL, day TEXT NOT NULL,
 n INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(code,kind,day));
CREATE TABLE IF NOT EXISTS observations(code TEXT NOT NULL, observed INTEGER NOT NULL, metrics TEXT NOT NULL,PRIMARY KEY(code,observed));
CREATE TABLE IF NOT EXISTS campaigns(
 code TEXT PRIMARY KEY, day TEXT NOT NULL, slot INTEGER NOT NULL, plan TEXT NOT NULL,
 state TEXT NOT NULL, token TEXT, media_until INTEGER, container TEXT, media_id TEXT UNIQUE, published INTEGER,
 permalink TEXT, metrics TEXT, synced INTEGER, issue TEXT, changed INTEGER, checksum TEXT,
 UNIQUE(day,slot));
CREATE TABLE IF NOT EXISTS runtime(key TEXT PRIMARY KEY,value TEXT NOT NULL);
"""


class Store:
    def __init__(self, path=None):
        self.path = Path(path or os.environ.get("DATA_DIR", ROOT / "state"))
        self.path.mkdir(mode=0o700, parents=True, exist_ok=True)
        key = os.environ.get("TABLECALL_KEY")
        material = os.getenv("TABLECALL_SECRET", "")
        if not key and len(material) >= 32:
            key = base64.urlsafe_b64encode(hashlib.sha256(("tablecall:v1:" + material).encode()).digest()).decode()
        if not key:
            if os.environ.get("PUBLIC_ORIGIN") or os.environ.get("RENDER_EXTERNAL_URL") or material:
                raise RuntimeError(
                    "Set a persistent TABLECALL_KEY or strong generated TABLECALL_SECRET before exposing this service"
                )
            f = self.path / "dev.key"
            if not f.exists():
                # The web service and Studio may start at the same time on a fresh volume.
                temp = self.path / (secrets.token_hex(12) + ".tmp")
                try:
                    with temp.open("xb") as out:
                        os.chmod(temp, 0o600)
                        out.write(Fernet.generate_key())
                    os.link(temp, f)
                except FileExistsError:
                    pass
                finally:
                    temp.unlink(missing_ok=True)
            key = f.read_text().strip()
        self.key = key.encode()
        self.cipher = Fernet(self.key)
        with self.db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)
            fingerprint = self.digest("key-check")
            db.execute("INSERT OR IGNORE INTO runtime VALUES('check',?)", (fingerprint,))
            if not hmac.compare_digest(
                db.execute("SELECT value FROM runtime WHERE key='check'").fetchone()[0], fingerprint
            ):
                raise RuntimeError("Wrong volume key. Restore the original before starting Tablecall.")

    @contextlib.contextmanager
    def db(self, write=False):
        c = sqlite3.connect(self.path / "app.sqlite", timeout=12, isolation_level=None)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA secure_delete=ON")
        try:
            if write:
                c.execute("BEGIN IMMEDIATE")
            yield c
            c.commit()
        except BaseException:
            c.rollback()
            raise
        finally:
            c.close()

    def pack(self, p):
        return self.cipher.encrypt(json.dumps(p, ensure_ascii=False).encode())

    def unpack(self, row):
        return json.loads(self.cipher.decrypt(row["payload"]))

    def digest(self, *s):
        return hmac.new(
            self.key, json.dumps(s, separators=(",", ":"), sort_keys=True).encode(), hashlib.sha256
        ).hexdigest()

    def limit(self, key, n, seconds):
        now = int(time.time())
        k = self.digest("rate", key)
        with self.db(True) as c:
            c.execute("DELETE FROM throttles WHERE expire<=?", (now,))
            return (
                c.execute(
                    """INSERT INTO throttles VALUES(?,1,?) ON CONFLICT(key) DO UPDATE SET n=n+1
            RETURNING n""",
                    (k, now + seconds),
                ).fetchone()[0]
                <= n
            )

    def cleanup(self, now):
        from .calls import record

        with self.db(True) as c:
            c.execute("DELETE FROM requests WHERE created<=?", (now - TTL,))
            c.execute("DELETE FROM invitations WHERE expires<=?", (now - TTL,))
            c.execute("DELETE FROM throttles WHERE expire<=?", (now,))
            expired = c.execute(
                """SELECT * FROM requests WHERE (status='queued' AND due<?)
                    OR (status IN ('dialing','ringing','talking') AND changed<?)""",
                (now - 900, now - 600),
            ).fetchall()
            for row in expired:
                # A lost callback must not leave unconfirmed transcriptions in storage.
                content = self.unpack(row)
                partial = any(q.get("confirmed") for q in content["questions"])
                record(self, c, row, content, "inconclusive" if partial else "failed", now)
            c.execute(
                "UPDATE attempts SET place=NULL,number_hash=NULL WHERE created<? AND place IS NOT NULL",
                (now - TTL,),
            )
            cutoff = now - 180 * DAY
            c.execute("DELETE FROM events WHERE day<date(?,'unixepoch')", (cutoff,))
            c.execute("DELETE FROM observations WHERE observed<=?", (cutoff,))
            c.execute(
                """INSERT INTO runtime VALUES('metrics-cutoff',?)
                   ON CONFLICT(key) DO UPDATE SET value=max(cast(value AS INTEGER),?)""",
                (str(cutoff), cutoff),
            )

    def id(self):
        return secrets.token_urlsafe(22)


def count(c, code, kind):
    """Only optional, aggregate campaign counts. No request or visitor IDs."""
    if code:
        c.execute(
            """INSERT INTO events VALUES(?,?,date('now'),1) ON CONFLICT(code,kind,day)
          DO UPDATE SET n=n+1""",
            (code, kind),
        )
