"""Local operator tools. Never expose an unauthenticated way to set phone destinations."""

import argparse
import getpass
import json
import re
import time
from datetime import datetime

from . import calls, partners
from .records import credit_log, reconcile, visible_reply
from .store import DAY, PLACES, TTL, Store, count


def approve(store, place, number, source, permission, dishes, start, end, days, valid_days=30):
    now = int(time.time())
    menu = partners.validate(place, number, source, dishes)
    partners.reference(permission)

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
    with store.db(True) as c:
        partners.enroll(store, c, place, number, source, permission, now, now + valid_days * DAY, a, b, days, menu)


def pause(store, place):
    now = int(time.time())
    with store.db(True) as c:
        invited = c.execute(
            "UPDATE invitations SET state='withdrawn',replied=? WHERE place=? AND state IN ('pending','accepted','active')",
            (now, place),
        ).rowcount
        if not c.execute("UPDATE restaurants SET optout=1 WHERE place=?", (place,)).rowcount and not invited:
            raise ValueError("Unknown partner")
        calls.withdraw_active(store, c, place, now)


def withdraw_reply(store, place, sid, now=None):
    """Private operator action after verifying the business request out of band.

    Require the complete provider ID, never a partial reference or the newest
    result at a venue. Withdrawing a reply cannot author a replacement.
    """
    now = now or int(time.time())
    if not re.fullmatch(r"CA[a-fA-F0-9]{32}", sid):
        raise ValueError("Use the full provider call identifier")
    with store.db(True) as c:
        matches = []
        for r in c.execute("SELECT * FROM requests WHERE place=? AND created>?", (place, now - TTL)):
            p = store.unpack(r)
            if p.get("sid") == sid:
                matches.append((r, p))
        if len(matches) != 1:
            raise ValueError("No unique active receipt for this place and call")
        r, p = matches[0]
        if r["status"] == "withdrawn":
            return
        if r["status"] not in ("answered", "inconclusive") or not any(q.get("confirmed") for q in p["questions"]):
            raise ValueError("No finished reply")
        p["withdrawn_at"] = now
        p["was_opened"] = bool(r["accessed"])
        p.pop("feedback", None)
        calls.discard_answers(p)
        credit_log(c, r, p)
        count(c, r["campaign"], "withdrawn")
        c.execute(
            "UPDATE requests SET status='withdrawn',accessed=NULL,payload=?,changed=? WHERE id=?",
            (store.pack(p), now, r["id"]),
        )


def audit(store):
    with store.db() as c:
        registered = sum(
            calls.registered(store, r)
            for r in c.execute("SELECT * FROM restaurants WHERE optout=0 AND expires>?", (time.time(),))
        )
        totals = c.execute(
            """SELECT currency,sum(CAST(cost AS REAL)) cost,count(*) n,count(cost) priced
            FROM attempts GROUP BY currency"""
        ).fetchall()
        history = c.execute("""SELECT r.*,a.cost,a.currency,a.seconds FROM requests r
         LEFT JOIN attempts a ON a.id=r.id ORDER BY r.created DESC""").fetchall()
    evidence = []
    feedback = None
    for row in history:
        p = store.unpack(row)
        if row["accessed"] and visible_reply(row, p):
            feedback = feedback or {"helped": 0, "missing": 0}
            if p.get("feedback") in feedback:
                feedback[p["feedback"]] += 1
        evidence.append(
            dict(
                reference=p.get("sid", "")[-10:].upper() or None,
                status=row["status"],
                provider_status=p.get("provider_status"),
                provider_checked=p.get("provider_checked"),
                provider_disputed=bool(p.get("provider_disputed")),
                withdrawn_at=p.get("withdrawn_at"),
                opened_before_withdrawal=p.get("was_opened"),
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
        "optional_feedback_on_visible_receipts": feedback,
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
    cmds.add_parser("invitations")
    partner = cmds.add_parser("invite")
    for field in ["place", "number", "source"]:
        partner.add_argument("--" + field, required=True)
    partner.add_argument(
        "--slots", nargs="+", required=True, help="One to five YYYY-MM-DDTHH:MM starts in Pacific time"
    )
    partner.add_argument("--dishes", nargs="*", default=[])
    partner.add_argument("--verified-business-contact", action="store_true", required=True)
    confirm = cmds.add_parser("activate")
    confirm.add_argument("--identifier", required=True)
    confirm.add_argument("--permission", required=True)
    confirm.add_argument("--verified-business-consent", action="store_true", required=True)
    cmds.add_parser("stop").add_argument("place")
    revoke = cmds.add_parser(
        "withdraw-reply", help="Permanently remove one finished reply after business verification"
    )
    revoke.add_argument("--place", required=True)
    revoke.add_argument("--verified-business-request", action="store_true", required=True)
    cmds.add_parser("audit").add_argument("--reconcile", action="store_true")
    args = vars(parser.parse_args())
    if args["command"] == "list":
        for k, v in PLACES.items():
            print(k, v["street"])
        return
    store = Store()
    cmd = args.pop("command")
    if cmd == "invite":
        args.pop("verified_business_contact")
        print(json.dumps(partners.invite(store, **args), indent=2))
        return
    if cmd == "invitations":
        print(json.dumps(partners.invitation_status(store), indent=2))
        return
    if cmd == "activate":
        args.pop("verified_business_consent")
        partners.activate(store, **args)
    if cmd == "approve":
        args.pop("verified_business_consent")
        approve(store, **args)
    if cmd == "stop":
        pause(store, args["place"])
    if cmd == "withdraw-reply":
        withdraw_reply(store, args["place"], getpass.getpass("Full provider call ID (hidden) ").strip())
    if cmd == "audit" and args["reconcile"]:
        reconcile(store)
    print(json.dumps(audit(store), indent=2))


if __name__ == "__main__":
    try:
        main()
    except ValueError:
        raise SystemExit(
            "Command rejected. Check business details, authorization, current invitation, opt-out status and time windows."
        ) from None
