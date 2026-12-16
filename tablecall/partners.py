"""Private links for a business to accept one pilot call. No public phone entry or self-activation."""

from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt

from . import calls
from .questions import Selection
from .store import PLACES, SF

WINDOW = 30 * 60
TERMS = (
    "I’m authorized to speak for this location. I agree to one automated allergy call from Tablecall at the listed business number during my selected window. "
    "Staff will be asked for permission before Twilio transcribes their replies. Tablecall reads the answers back and privately shares confirmed wording with the diner for seven days. "
    "Tablecall does not record call audio. The phone and speech providers may keep service records."
)


class Choice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(pattern=r"^[A-Za-z0-9_-]{30}$")
    action: Literal["read", "accept", "decline", "withdraw"]
    slot: StrictInt | None = None
    agree: StrictBool = False


def valid_phone(number):
    return bool(
        re.fullmatch(r"\+1(?:415|628)[2-9]\d{6}", number)
        and not re.fullmatch(r"\+1(?:415|628)55501\d\d", number)
        and not re.fullmatch(r"\+1(?:415|628)[2-9]11\d{4}", number)
        and number != os.environ.get("TWILIO_FROM")
    )


def validate(place, number, source, dishes):
    if place not in PLACES:
        raise ValueError("Unknown directory ID")
    if not valid_phone(number):
        raise ValueError("Only verified local business lines are supported")
    url = urlsplit(source)
    if (
        url.scheme != "https"
        or not url.hostname
        or "." not in url.hostname
        or url.username
        or url.password
        or url.query
        or url.fragment
        or len(source) > 450
        or re.search(r"[\s\\\x00-\x1f]", source)
        or not re.fullmatch("[a-zA-Z0-9.-]+", url.netloc)
    ):
        raise ValueError("Use the public, canonical HTTPS business page without parameters")
    if len(dishes) > 25:
        raise ValueError("Use a concise list of up to 25 verified menu items")
    return list(
        dict.fromkeys(
            Selection(place=place, dish=d, scope="dish", allergens=["Peanuts"], topics=["ingredients"]).dish
            for d in dishes
        )
    )


def eligible(store, c, place, number, now, invitation=None):
    blocked = (
        c.execute("SELECT 1 FROM restaurants WHERE (place=? OR number=?) AND optout=1", (place, number)).fetchone()
        or c.execute(
            "SELECT 1 FROM suppressed WHERE key IN (?,?)",
            (store.digest("place", place), store.digest("phone", number)),
        ).fetchone()
    )
    if blocked:
        raise ValueError("Previous opt-out. Do not dial.")
    if calls.busy(c, place, now):
        raise ValueError("Outstanding request or recent call")
    if c.execute(
        """SELECT 1 FROM invitations WHERE (place=? OR phone_hash=?) AND expires>?
              AND state IN ('pending','accepted','active') AND id!=?""",
        (place, store.digest("phone", number), now, invitation or ""),
    ).fetchone():
        raise ValueError("Resolve the outstanding invitation first")
    if c.execute("SELECT 1 FROM restaurants WHERE number=? AND place!=?", (number, place)).fetchone():
        raise ValueError("That number is already registered to a different location")


def reference(permission):
    if len(permission.strip()) < 12 or len(permission) > 200:
        raise ValueError("Supply the non-personal consent evidence reference, never private correspondence")


def enroll(store, c, place, number, source, permission, now, expires, a, b, days, menu, invitation=None):
    eligible(store, c, place, number, now, invitation)
    c.execute(
        """INSERT INTO restaurants VALUES (?,?,?,?,?,?,?,?,?,0,?)
        ON CONFLICT(place) DO UPDATE SET number=excluded.number,source=excluded.source,permission=excluded.permission,
        verified=excluded.verified,expires=excluded.expires,opens=excluded.opens,closes=excluded.closes,
        days=excluded.days,dishes=excluded.dishes""",
        (
            place,
            number,
            source,
            calls.permission_for(store, place, number, source, permission),
            now,
            expires,
            a,
            b,
            days,
            json.dumps(menu),
        ),
    )


def invite(store, place, number, source, slots, dishes):
    now = int(time.time())
    menu = validate(place, number, source, dishes)
    if not re.fullmatch("https://[a-zA-Z0-9.-]+", calls.origin()):
        raise ValueError("Set an HTTPS origin before issuing any private links")
    if not 1 <= len(slots) <= 5:
        raise ValueError("Offer between one and five windows")
    today = datetime.fromtimestamp(now, SF).date()
    options = []
    for raw in slots:
        slot = datetime.strptime(raw, "%Y-%m-%dT%H:%M").replace(tzinfo=SF)
        if not (
            0 <= (slot.date() - today).days <= 6
            and slot.timestamp() > now + 600
            and 540 <= slot.hour * 60 + slot.minute <= 1170
        ):
            raise ValueError("Choose upcoming Pacific half-hour windows within six days, 09:00–20:00")
        options.append(int(slot.timestamp()))
    options = sorted(set(options))
    token = store.id()
    key = store.id()
    data = store.pack(
        dict(number=number, source=source, location=calls.location(place), dishes=menu, slots=options, terms=TERMS)
    )
    with store.db(True) as c:
        eligible(store, c, place, number, now)
        if c.execute("SELECT 1 FROM restaurants WHERE place=? AND expires>?", (place, now)).fetchone():
            raise ValueError("This location already has live permission")
        c.execute(
            "INSERT INTO invitations VALUES(?,?,?,?,?,?,'pending',NULL,?)",
            (
                key,
                store.digest("invite", token),
                place,
                store.digest("phone", number),
                now,
                options[-1] + WINDOW,
                data,
            ),
        )
    # The fragment never enters URL logs or referrer headers. Keep this link private.
    return {"id": key, "link": calls.origin() + "/partner#" + token, "sent": False}


def invitation_status(store):
    with store.db() as c:
        invitations = c.execute("SELECT * FROM invitations ORDER BY created DESC").fetchall()
    return [
        dict(
            id=r["id"],
            place=r["place"],
            state=r["state"] if r["expires"] > time.time() else "expired",
            replied=r["replied"],
            window_pt=datetime.fromtimestamp(p["slot"], SF).isoformat() if p.get("slot") else None,
        )
        for r in invitations
        for p in [store.unpack(r)]
    ]


def choose(store, choice, now):
    with store.db(True) as c:
        r = c.execute(
            "SELECT * FROM invitations WHERE proof=? AND expires>?", (store.digest("invite", choice.token), now)
        ).fetchone()
        if not r:
            raise ValueError("This invitation is unavailable or has expired.")
        p = store.unpack(r)
        state = r["state"]
        remaining = [v for v in p["slots"] if v > now]
        if choice.action == "accept":
            if (
                state != "pending"
                or choice.slot not in remaining
                or not choice.agree
                or p["terms"] != TERMS
                or not p.get("location")
                or p["location"] != calls.location(r["place"])
            ):
                raise ValueError("Please review the current invitation and choose a future window.")
            state = "accepted"
            p["slot"] = choice.slot
            c.execute(
                """UPDATE invitations SET state='accepted',replied=?,expires=?,payload=? WHERE id=?""",
                (now, choice.slot + WINDOW, store.pack(p), r["id"]),
            )
        elif choice.action in ("decline", "withdraw"):
            allowed = state == "pending" if choice.action == "decline" else state in ("accepted", "active")
            if not allowed:
                raise ValueError("This invitation has already changed. Please reopen the link.")
            state = "declined" if state == "pending" else "withdrawn"
            for k in (store.digest("place", r["place"]), r["phone_hash"]):
                c.execute("INSERT OR IGNORE INTO suppressed VALUES(?)", (k,))
            if r["state"] == "active":
                c.execute("UPDATE restaurants SET optout=1 WHERE place=?", (r["place"],))
                calls.withdraw_active(store, c, r["place"], now)
            c.execute("UPDATE invitations SET state=?,replied=? WHERE id=?", (state, now, r["id"]))
        # A retired location can still read and withdraw its original consent.
        place = p.get("location") or PLACES.get(r["place"]) or {"name": "Former listing", "street": ""}
        return dict(
            name=place["name"],
            street=place["street"],
            source=p["source"],
            number=p["number"],
            dishes=p["dishes"],
            state=state,
            terms=p["terms"],
            duration=WINDOW,
            options=remaining if state == "pending" else [],
            slot=p.get("slot"),
        )


def activate(store, identifier, permission):
    reference(permission)
    now = int(time.time())
    with store.db(True) as c:
        r = c.execute("SELECT * FROM invitations WHERE id=? AND state='accepted'", (identifier,)).fetchone()
        if not r or not r["replied"] or r["expires"] < now + 300:
            raise ValueError("A current accepted invitation is required")
        p = store.unpack(r)
        if (
            p["terms"] != TERMS
            or p["slot"] not in p["slots"]
            or r["expires"] != p["slot"] + WINDOW
            or not p.get("location")
            or p["location"] != calls.location(r["place"])
        ):
            raise ValueError("Permission details changed")
        menu = validate(r["place"], p["number"], p["source"], p["dishes"])
        start = datetime.fromtimestamp(p["slot"], SF)
        a = start.hour * 60 + start.minute
        evidence = dict(reference=permission, terms=p["terms"], at=r["replied"], slot=p["slot"])
        enroll(
            store,
            c,
            r["place"],
            p["number"],
            p["source"],
            evidence,
            now,
            r["expires"],
            a,
            a + WINDOW // 60,
            str(start.weekday()),
            menu,
            r["id"],
        )
        c.execute("UPDATE invitations SET state='active' WHERE id=?", (r["id"],))
