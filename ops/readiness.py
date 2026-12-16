"""Redacted launch checks. Optional HTTPS reads only. Never dial, enroll anyone or publish."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import time
from collections import Counter
from datetime import datetime, timezone

import httpx

from studio.instagram import configured, read_setting
from studio.runtime import history, movie, publishing
from tablecall import calls
from tablecall.ops import audit
from tablecall.questions import window
from tablecall.store import PLACES, SF, Store


def check_app():
    # The host is the operator's configured service. Refuse redirects or a subpath.
    base = calls.origin()
    if not re.fullmatch(r"https://[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", base):
        return None
    try:
        with httpx.Client(timeout=10, follow_redirects=False) as client:
            health = client.get(base + "/health")
            boot = client.get(base + "/api/bootstrap")
            page = client.get(base + "/ig")
        return bool(
            all(r.status_code == 200 for r in (health, boot, page))
            and health.json().get("worker") is True
            and {p["id"] for p in boot.json()["places"]} == set(PLACES)
            and "Tablecall" in page.text
        )
    except (httpx.HTTPError, KeyError, ValueError, TypeError, AttributeError):
        return False


def check_line():
    # IncomingPhoneNumbers is a lookup for the owned outbound line. It cannot start a call.
    number = os.getenv("TWILIO_FROM", "")
    if not (
        re.fullmatch(r"\+1[2-9]\d{9}", number)
        and os.getenv("TWILIO_AUTH_TOKEN")
        and re.fullmatch(r"AC[0-9a-fA-F]{32}", os.getenv("TWILIO_ACCOUNT_SID", ""))
    ):
        return None
    try:
        response = httpx.get(
            calls.endpoint().removesuffix("/Calls") + "/IncomingPhoneNumbers.json",
            auth=calls.auth(),
            params={"PhoneNumber": number},
            timeout=10,
            follow_redirects=False,
        )
        return bool(
            response.status_code == 200
            and any(
                r.get("phone_number") == number
                and r.get("account_sid") == calls.auth()[0]
                and r.get("capabilities", {}).get("voice") is True
                for r in response.json()["incoming_phone_numbers"]
            )
        )
    except (httpx.HTTPError, KeyError, ValueError, TypeError, AttributeError):
        return False


def current(stamp, now, age):
    return 0 <= now - int(stamp) <= age if stamp and str(stamp).isdigit() else None


def same_file(path, expected):
    if not path.is_file() or not expected:
        return False
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == expected


def readiness(store, *, remote=False, now=None):
    now = now or int(time.time())
    date = datetime.fromtimestamp(now, SF).date().isoformat()
    with store.db() as c:
        partners = [
            r
            for r in c.execute("SELECT * FROM restaurants WHERE optout=0 AND expires>?", (now,))
            if calls.registered(store, r)
        ]
        opportunities = sum(1 for p in partners if window(p, now) and not calls.busy(c, p["place"], now))
        room = calls.capacity(c)
        pulse = c.execute("SELECT value FROM runtime WHERE key='pulse'").fetchone()
        observations = c.execute("SELECT count(*) FROM observations").fetchone()[0]
    board = history(store)
    published = [
        r for r in board if r["state"] == "published" and r["published"] and r["media_id"] and r["permalink"]
    ]
    observed = [r for r in published if r["synced"] and r["metrics"]]
    codes = {r["code"] for r in observed}
    todays = [r for r in board if r["day"] == date]
    available = sum(1 for r in todays if same_file(movie(store, r), r["checksum"]))
    informed = [r for r in board if set(r["plan"].get("evidence", [])) & codes and r["checksum"]]
    proof = audit(store)
    per_area = Counter(p["area"] for p in PLACES.values())
    identity = read_setting(store, "studio-identity")
    profile = read_setting(store, "studio-public-name")
    matches = profile == os.getenv("IG_USERNAME", "").lstrip("@").lower() if profile and configured() else None
    website = check_app() if remote else None
    number = check_line() if remote else None
    return {
        "checked_at_utc": datetime.fromtimestamp(now, timezone.utc).isoformat(),
        "pacific_date": date,
        "scope": "Single local store. A configured switch or matching file is not a completed customer interaction. Null means no measurement. No calls, submissions or publication performed.",
        "deployment": {
            "historical_listings": dict(per_area),
            "public_origin_set": bool(calls.origin()),
            "https_worker_directory_and_bio_page": website,
            "web_worker_heartbeat_recent": current(pulse[0] if pulse else None, now, 130),
            "persistent_volume_confirmed": None,
        },
        "calling": {
            "enabled_and_configured": calls.enabled(),
            "owned_voice_number_found": number,
            "remaining_attempt_capacity_available": room,
            "operator_enrolled_locations": len(partners),
            "eligible_windows_within_24h": opportunities,
            "attempts": proof["attempts"],
            "unpriced_attempts": proof["unpriced_attempts"],
            "opened_staff_replies_with_provider_match": proof["provider_checked_replies_opened"],
            "log_conflicts": sum(1 for r in proof["recent"] if r["provider_disputed"]),
            "retained_withdrawal_notices": sum(r["status"] == "withdrawn" for r in proof["recent"]),
            "voluntary_ratings": proof["optional_feedback_on_visible_receipts"],
            "independent_staff_accuracy_review": None,
        },
        "studio": {
            "worker_heartbeat_recent": current(read_setting(store, "studio-beat"), now, 180),
            "profile_configured": configured(),
            "recent_professional_identity_match": current(identity, now, 7200) if matches else matches,
            "publish_switch_and_declared_bio_link": publishing(),
            "daily_slots": len(todays),
            "daily_videos_matching_expected_sha256": available,
            "recent_provider_confirmed_reels": len(published),
            "signed_out_playback_verified": None,
            "clips_with_insights": len(observed),
            "insights_samples_stored": observations,
            "rendered_plans_referencing_observed_media": len(informed),
            "unresolved_jobs": sum(1 for r in board if r.get("issue")),
        },
        "limits": [
            "HTTPS and phone-line checks run only with --remote and corresponding settings. They cannot check budget, consent, actual routing, public playback or subjective quality.",
            "Call evidence is limited to retained private receipts. Studio counts cover up to 270 recent slots. Sample counts do not measure reach.",
            "Inspect the signed-out playback report separately. A plan reference alone cannot demonstrate that a particular change was warranted.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--remote", action="store_true", help="Check the configured HTTPS app and look up the owned Twilio line"
    )
    args = parser.parse_args()
    print(json.dumps(readiness(Store(), remote=args.remote), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
