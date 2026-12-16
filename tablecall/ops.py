"""Local operator tools. Never expose an unauthenticated way to set phone destinations."""

import argparse
import json
import os
import re
import time
from datetime import datetime
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

import httpx

from . import calls
from .questions import Selection
from .store import DAY, PLACES, Store


def approve(store, place, number, source, permission, dishes, start, end, days, valid_days=30):
    now = int(time.time())
    if place not in PLACES:
        raise ValueError("Unknown directory ID")
    if (
        not re.fullmatch(r"\+1(?:415|628)[2-9]\d{6}", number)
        or "55501" in number
        or number == os.environ.get("TWILIO_FROM")
    ):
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
    ):
        raise ValueError("Use the public, canonical HTTPS business page without parameters")
    if len(permission.strip()) < 12 or len(permission) > 200:
        raise ValueError("Supply the non-personal consent evidence reference, not any private correspondence")

    def minutes(s):
        t = datetime.strptime(s, "%H:%M")
        return t.hour * 60 + t.minute

    a, b = minutes(start), minutes(end)
    if (
        a < 9 * 60
        or b > 20 * 60
        or b - a < 10
        or not re.fullmatch("[0-6]{1,7}", days)
        or not 1 <= valid_days <= 30
    ):
        raise ValueError("Use 09:00–20:00 Pacific, at least 10 minutes, weekdays 0-6, expiry 1–30 days")
    menu = [
        Selection(place=place, dish=d, scope="dish", allergens=["Peanuts"], topics=["ingredients"]).dish
        for d in dishes
    ]
    with store.db(True) as c:
        if c.execute(
            "SELECT 1 FROM restaurants WHERE (place=? OR number=?) AND optout=1", (place, number)
        ).fetchone():
            raise ValueError("Previous opt-out. Do not dial.")
        if calls.busy(c, place, now):
            raise ValueError("Outstanding request or recent call")
        c.execute(
            """INSERT INTO restaurants VALUES (?,?,?,?,?,?,?,?,?,0,?)
         ON CONFLICT(place) DO UPDATE SET number=excluded.number,source=excluded.source,permission=excluded.permission,
         verified=excluded.verified,expires=excluded.expires,opens=excluded.opens,closes=excluded.closes,
         days=excluded.days,dishes=excluded.dishes""",
            (
                place,
                number,
                source,
                store.pack(permission),
                now,
                now + valid_days * DAY,
                a,
                b,
                days,
                json.dumps(menu),
            ),
        )


def pause(store, place):
    now = int(time.time())
    with store.db(True) as c:
        if not c.execute("UPDATE restaurants SET optout=1 WHERE place=?", (place,)).rowcount:
            raise ValueError("Unknown partner")
        c.execute(
            "UPDATE requests SET status='cancelled',changed=? WHERE place=? AND status='queued'", (now, place)
        )


def reconcile(store):
    if not os.getenv("TWILIO_ACCOUNT_SID") or not os.getenv("TWILIO_AUTH_TOKEN"):
        raise ValueError("Twilio credentials missing")
    with store.db() as c:
        rows = c.execute("""SELECT r.* FROM requests r JOIN attempts a ON r.id=a.id
          WHERE a.cost IS NULL AND r.status NOT IN ('dialing','ringing','talking')""").fetchall()
    for row in rows:
        p = store.unpack(row)
        sid = p.get("sid")
        if not sid:
            continue
        try:
            result = httpx.get(calls.endpoint() + "/" + sid + ".json", auth=calls.auth(), timeout=12)
            if not result.is_success:
                raise ValueError("Could not verify provider record")
            data = result.json()
            if (
                data.get("sid") != sid
                or data.get("to") != p["number"]
                or data.get("from") != p["from"]
                or data.get("account_sid") != calls.auth()[0]
            ):
                raise ValueError("Provider identity mismatch")
            state = data.get("status")
            if state not in ("completed", "failed", "no-answer", "busy", "canceled"):
                continue
            price = None
            currency = data.get("price_unit")
            seconds = data.get("duration")
            if seconds is not None:
                seconds = int(seconds)
                if seconds < 0:
                    raise ValueError("Invalid call duration")
            if data.get("price") is not None and currency:
                price = abs(Decimal(data["price"]))
                if not price.is_finite():
                    raise ValueError("Invalid call price")
            with store.db(True) as c:
                # Re-read in case the diner deleted this request while we contacted the provider.
                fresh = c.execute("SELECT * FROM requests WHERE id=?", (row["id"],)).fetchone()
                if not fresh:
                    continue
                evidence = store.unpack(fresh)
                evidence["provider_status"] = state
                evidence["provider_checked"] = int(time.time())
                c.execute("UPDATE requests SET payload=? WHERE id=?", (store.pack(evidence), row["id"]))
                c.execute(
                    "UPDATE attempts SET cost=?,currency=?,seconds=? WHERE id=?",
                    (str(price) if price is not None else None, currency, seconds, row["id"]),
                )
        except (httpx.HTTPError, InvalidOperation, TypeError):
            raise ValueError("Provider unavailable or invalid price") from None


def audit(store):
    with store.db() as c:
        registered = c.execute(
            "SELECT count(*) FROM restaurants WHERE optout=0 AND expires>?", (time.time(),)
        ).fetchone()[0]
        totals = c.execute(
            """SELECT currency,sum(CAST(cost AS REAL)) cost,count(*) n,count(cost) priced
            FROM attempts GROUP BY currency"""
        ).fetchall()
        history = c.execute("""SELECT r.*,a.cost,a.currency,a.seconds FROM requests r
         LEFT JOIN attempts a ON a.id=r.id ORDER BY r.created DESC""").fetchall()
    evidence = []
    for row in history:
        p = store.unpack(row)
        evidence.append(
            dict(
                reference=p.get("sid", "")[-10:].upper() or None,
                status=row["status"],
                provider_status=p.get("provider_status"),
                provider_checked=p.get("provider_checked"),
                created=row["created"],
                started=p.get("started"),
                opted_in=p.get("consent"),
                confirmed=sum(bool(q.get("confirmed")) for q in p["questions"]),
                flagged=sum(bool(q.get("unclear")) for q in p["questions"] if q.get("confirmed")),
                role_supplied=bool(p.get("role") and "unclear" not in p["role"]),
                questions=len(p["questions"]),
                result_opened=row["accessed"],
                seconds=row["seconds"],
                voice_cost=row["cost"],
                currency=row["currency"],
            )
        )
    return {
        "eligible_partners": registered,
        "calling_configured": calls.enabled(),
        "attempts": sum(x["n"] for x in totals),
        "unpriced_attempts": sum(x["n"] - x["priced"] for x in totals),
        "provider_checked_replies_opened": sum(
            bool(
                r["provider_checked"]
                and r["provider_status"] == "completed"
                and r["seconds"]
                and r["opted_in"]
                and r["confirmed"]
                and r["result_opened"]
            )
            for r in evidence
        ),
        "voice_charges": [dict(x) for x in totals],
        "recent": evidence,
        "note": "Provider call price only. Speech, numbers, taxes and hosting are separate. Unknown charges remain null. The private receipt expires after seven days.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest="command", required=True)
    cmds.add_parser("list")
    a = cmds.add_parser("approve")
    for key in ("place", "number", "source", "permission", "start", "end", "days"):
        a.add_argument("--" + key, required=True)
    a.add_argument("--dishes", nargs="*", default=[])
    a.add_argument("--valid-days", type=int, default=30)
    a.add_argument(
        "--verified-business-consent",
        action="store_true",
        required=True,
        help="I verified the business phone and specific permission to receive automated transcribed allergy calls",
    )
    cmds.add_parser("stop").add_argument("place")
    cmds.add_parser("audit").add_argument("--reconcile", action="store_true")
    args = vars(parser.parse_args())
    if args["command"] == "list":
        for k, v in PLACES.items():
            print(k, v["street"])
        return
    store = Store()
    cmd = args.pop("command")
    if cmd == "approve":
        args.pop("verified_business_consent")
        approve(store, **args)
    if cmd == "stop":
        pause(store, args["place"])
    if cmd == "audit" and args["reconcile"]:
        reconcile(store)
    print(json.dumps(audit(store), indent=2))


if __name__ == "__main__":
    main()
