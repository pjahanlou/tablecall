"""First-party attribution and Instagram insights stay separate. Missing observations are never zero-filled."""

import time
from collections import defaultdict
from statistics import median

METRICS = (
    "views",
    "reach",
    "saved",
    "shares",
    "comments",
    "likes",
    "ig_reels_avg_watch_time",
    "ig_reels_video_view_total_time",
    "reels_skip_rate",
)


def ratio(a, b):
    return round(a / b, 4) if isinstance(a, (int, float)) and isinstance(b, (int, float)) and b > 0 else None


def summarize(row, now):
    meta = row.get("metrics") or {}
    plan = row["plan"]
    launched = row.get("published")
    events = row.get("events") if launched else None
    watch = ratio(meta.get("ig_reels_avg_watch_time"), plan["seconds"] * 1000)
    return {
        "code": row["code"],
        "day": row["day"],
        "hook": plan["hook"],
        "style": plan["style"],
        "format": plan["format"],
        "state": row["state"],
        "link": row.get("permalink"),
        "last_synced": row.get("synced"),
        "issue": row.get("issue"),
        "instagram": {k: meta.get(k) for k in METRICS},
        "avg_watch_over_length": watch,
        "opt_in": events,
        "delivered_per_reached_account": ratio(events.get("delivered") if events else None, meta.get("reach")),
        "mature": bool(
            launched
            and row.get("synced")
            and row["synced"] - launched >= 86400
            and now >= row["synced"]
            and (meta.get("reach") or 0) >= 100
            and watch is not None
        ),
    }


def insights(rows, now=None):
    now = now or time.time()
    summaries = [summarize(r, now) for r in rows]
    groups = defaultdict(list)
    for r in summaries:
        if r["mature"]:
            groups[r["style"]].append(r)
    eligible = {}
    for style, group in groups.items():
        if len(group) < 2 or len({r["format"] for r in group}) < 2:
            continue
        earned = [r["delivered_per_reached_account"] for r in group]
        eligible[style] = {
            "reels": len(group),
            "median_watch_ratio": round(median(r["avg_watch_over_length"] for r in group), 3),
            "median_delivered_per_reach": median(earned) if all(x is not None for x in earned) else None,
            "codes": [r["code"] for r in group],
        }
    result = {
        "reels": summaries,
        "cohorts": eligible,
        "suggestion": None,
        "replicate": None,
        "comparator": None,
        "evidence": [],
        "reason": "No comparable evidence yet. Vary openings and subjects. Require two hooks with two Reels each across formats, 100+ reached per Reel and a 24h follow-up.",
        "limits": "Descriptive, not causal. Average watch includes replays, not a retention curve. Optional codes undercount and can be shared. Counts refer to events, not unique people. Missing means unavailable.",
    }
    # Small first-day differences can direct replication, never a declaration of a winner.
    early = [
        r
        for r in summaries
        if r["last_synced"]
        and r["avg_watch_over_length"] is not None
        and (r["instagram"]["reach"] or 0) >= 30
        and r["state"] == "published"
    ]
    if len(eligible) < 2 and len({v["style"] for v in early}) >= 3:
        cohort = sorted(early, key=lambda s: s["day"], reverse=True)[:6]
        best = max(cohort, key=lambda v: v["avg_watch_over_length"])
        contrast = [v for v in cohort if v["style"] != best["style"]]
        if contrast:
            low = min(contrast, key=lambda v: v["avg_watch_over_length"])
            if best["avg_watch_over_length"] - low["avg_watch_over_length"] >= 0.05:
                result.update(
                    replicate=best["style"],
                    comparator=low["style"],
                    evidence=[best["code"], low["code"]],
                    reason=f"Small sample. Test {best['style']} and {low['style']} in different formats. Average watch relative to length was {best['avg_watch_over_length']:.0%} vs {low['avg_watch_over_length']:.0%}. No winner yet.",
                )
    if len(eligible) >= 2:
        measures = [v["median_delivered_per_reach"] for v in eligible.values()]
        metric = (
            "median_delivered_per_reach"
            if None not in measures
            and max(measures) > 0
            and sum(((r["opt_in"] or {}).get("delivered") or 0) for r in summaries if r["mature"]) >= 6
            else "median_watch_ratio"
        )
        best = max(eligible, key=lambda s: eligible[s][metric])
        worst = min(eligible, key=lambda s: eligible[s][metric])
        gap = eligible[best][metric] - eligible[worst][metric]
        if gap >= (0.05 if metric == "median_watch_ratio" else 0.001):
            result.update(
                suggestion=best,
                comparator=worst,
                evidence=eligible[best]["codes"] + eligible[worst]["codes"],
                reason=f"Retest {best} against {worst}. {metric} was {eligible[best][metric]:.4f} vs {eligible[worst][metric]:.4f}. Topic and time could explain the gap; rotate formats and times before scaling.",
            )
        else:
            result["reason"] = "Observed differences too small for a preference. Continue rotating hooks."
    return result
