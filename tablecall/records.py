"""Independent read-only phone-log matching. Never retry a dial or keep data after a receipt is gone."""

from __future__ import annotations

import os
import re
import time
from decimal import Decimal, InvalidOperation

import httpx

from . import calls
from .store import DAY, TTL, count

DELAYS = (60, 600, 3600, 21600, DAY)
TERMINAL = {"completed", "failed", "no-answer", "busy", "canceled"}


class Disputed(ValueError):
    pass


def lookup(p):
    sid = p["sid"]
    try:
        result = httpx.get(calls.endpoint() + "/" + sid + ".json", auth=calls.auth(), timeout=12)
        if not result.is_success:
            raise ValueError("No phone record available")
        raw = result.json()
        if not isinstance(raw, dict):
            raise ValueError("Invalid provider record")
        match = {"sid": sid, "from": p["from"], "to": p["number"], "account_sid": calls.auth()[0]}
        if any(raw.get(k) != v for k, v in match.items()):
            raise Disputed("Provider identity mismatch")
        if raw.get("direction", "outbound-api") != "outbound-api":
            raise Disputed("Provider call direction mismatch")
        state = raw.get("status")
        if state not in TERMINAL:
            return None
        if p.get("consent") and state != "completed":
            raise Disputed("Provider status mismatch")
        seconds = raw.get("duration")
        if seconds is not None:
            if not re.fullmatch(r"\d{1,6}", str(seconds)):
                raise ValueError("Invalid duration")
            seconds = int(seconds)
            if p.get("consent") and not seconds:
                raise Disputed("Provider duration mismatch")
        # Wait for a positive duration before representing a staff interaction as matched.
        if p.get("consent") and seconds is None:
            return None
        price = None
        currency = raw.get("price_unit")
        if not re.fullmatch("[A-Z]{3}", str(currency or "")):
            currency = None
        if raw.get("price") is not None and currency:
            try:
                amount = abs(Decimal(str(raw["price"])))
                if amount.is_finite() and amount < 10000:
                    price = str(amount)
            except InvalidOperation:
                pass
        return state, seconds, price, currency
    except Disputed:
        raise
    except (httpx.HTTPError, KeyError, ValueError, TypeError, OverflowError):
        raise ValueError("No valid phone record available") from None


def visible_reply(row, p):
    return (
        row["status"] in ("answered", "inconclusive")
        and not p.get("provider_disputed")
        and any(q.get("confirmed") for q in p["questions"])
    )


def credit_log(c, row, p, *, opening=False):
    """Order independent. Opening and log verification can race. Caller holds the write lock."""
    if not row["campaign"] or not (opening or row["accessed"]):
        return
    valid = bool(
        visible_reply(row, p)
        and p.get("provider_checked")
        and p.get("provider_status") == "completed"
        and p.get("provider_seconds")
    )
    metrics = ("matched_opened", "matched_complete") if row["status"] == "answered" else ("matched_opened",)
    if valid and not p.get("credited_log"):
        p["credited_log"] = c.execute("SELECT date('now')").fetchone()[0]
        for metric in metrics:
            count(c, row["campaign"], metric)
    elif not valid and p.get("credited_log"):
        credited = p.pop("credited_log")
        for metric in metrics:
            c.execute(
                "UPDATE events SET n=n-1 WHERE n>0 AND code=? AND kind=? AND day=?",
                (row["campaign"], metric, credited),
            )


def save(store, key, sid, now, log, disputed=False):
    with store.db(True) as c:
        r = c.execute("SELECT * FROM requests WHERE id=? AND created>?", (key, now - TTL)).fetchone()
        if not r:
            return
        p = store.unpack(r)
        if p.get("sid") != sid:
            return
        if disputed:
            if not p.get("provider_disputed"):
                count(c, r["campaign"], "disputed")
            p["provider_disputed"] = True
            p.pop("provider_checked", None)
        elif log:
            state, seconds, price, currency = log
            p.pop("provider_disputed", None)
            p.update(provider_checked=now, provider_status=state, provider_seconds=seconds)
            c.execute(
                """UPDATE attempts SET cost=coalesce(?,cost),currency=coalesce(?,currency),
                      seconds=coalesce(?,seconds) WHERE id=?""",
                (price, currency, seconds, key),
            )
        credit_log(c, r, p)
        c.execute("UPDATE requests SET payload=? WHERE id=?", (store.pack(p), key))


def reconcile(store, *, automatic=False, now=None):
    """Automatic mode reserves at most one lookup per tick with per-record backoff."""
    if not os.getenv("TWILIO_ACCOUNT_SID") or not os.getenv("TWILIO_AUTH_TOKEN"):
        raise ValueError("Twilio credentials missing")
    now = now or int(time.time())
    queue = []
    with store.db(automatic) as c:
        rows = c.execute(
            """SELECT r.* FROM requests r JOIN attempts a ON r.id=a.id
          WHERE a.cost IS NULL AND r.status NOT IN ('dialing','ringing','talking','queued') AND r.created>?
          ORDER BY r.changed""",
            (now - TTL,),
        )
        for row in rows:
            p = store.unpack(row)
            if not p.get("sid"):
                continue
            if automatic:
                if p.get("provider_disputed") or p.get("check_after", row["changed"] + 5) > now:
                    continue
                index = min(p.get("checks", 0), len(DELAYS) - 1)
                p.update(check_after=now + DELAYS[index], checks=index + 1)
                c.execute("UPDATE requests SET payload=? WHERE id=?", (store.pack(p), row["id"]))
            queue.append((row["id"], p))
            if automatic:
                break
    for key, p in queue:
        try:
            record = lookup(p)
        except Disputed:
            save(store, key, p["sid"], now, None, disputed=True)
            raise
        if record:
            save(store, key, p["sid"], now, record)
    return len(queue)
