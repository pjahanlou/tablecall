"""Owner-only report with time-stamped observations, creative choices and voluntary aggregate events."""

from __future__ import annotations

import json
import time
from collections import defaultdict

from .learning import METRICS, insights
from .runtime import EVENTS, history


def evidence(store):
    rows = history(store)
    now = int(time.time())
    campaign = {r["code"]: r for r in rows if r["state"] == "published" and r.get("published")}
    result = insights(rows, now)
    observations = defaultdict(list)
    by_day = defaultdict(dict)
    with store.db() as c:
        for r in c.execute("SELECT code,observed,metrics FROM observations ORDER BY observed"):
            if r["code"] not in campaign:
                continue
            raw = json.loads(r["metrics"])
            counts = raw.get("_counts")
            observations[r["code"]].append(
                {
                    "observed_at": r["observed"],
                    "hours_since_publication": round((r["observed"] - campaign[r["code"]]["published"]) / 3600, 2),
                    "values": {k: raw.get(k) for k in METRICS},
                    "opt_in_at_check": {k: counts.get(k) for k in EVENTS} if isinstance(counts, dict) else None,
                }
            )
        for r in c.execute("SELECT code,kind,day,n FROM events ORDER BY day"):
            code = r["code"]
            if code not in campaign or r["kind"] not in (campaign[code]["events"] or {}):
                continue
            by_day[code].setdefault(r["day"], {})[r["kind"]] = r["n"]
    for record, r in zip(result["reels"], rows, strict=True):
        code = r["code"]
        record["samples"] = observations.get(code, [])
        record["counted_events_by_utc_day"] = by_day.get(code) if code in campaign else None
        record["decision"] = {
            "reason": r["plan"].get("rationale"),
            "prior_media_codes": r["plan"].get("evidence", []),
            "scheduled_slot_pacific": ("08:15", "12:15", "17:15")[r["slot"]],
        }
    result["exported_at"] = now
    result["units"] = (
        "Unix seconds for timestamps. Platform watch times are milliseconds. Counts are events. Daily events list only counters that exist. Use opt_in for current totals and opt_in_at_check for aggregate counts as observed. Later call disputes exclude a clip’s conversion data from opening comparisons."
    )
    return result
