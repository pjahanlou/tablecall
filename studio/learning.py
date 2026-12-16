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
    "profile_visits",
    "follows",
    "link_clicks",
)


def ratio(a, b):
    return round(a / b, 4) if isinstance(a, (int, float)) and isinstance(b, (int, float)) and b > 0 else None


def summarize(row, now):
    meta = row.get("metrics") or {}
    plan = row["plan"]
    launched = row.get("published")
    events = row.get("events") if launched else None
    ratings = (events or {}).get("helped"), (events or {}).get("missing")
    matched = (
        events.get("matched_complete")
        if events and events.get("matched_opened") == events.get("delivered")
        else None
    )
    watch = ratio(meta.get("ig_reels_avg_watch_time"), plan["seconds"] * 1000)
    return {
        "code": row["code"],
        "day": row["day"],
        "published": launched,
        "hook": plan["hook"],
        "action": plan.get("action", "build"),
        "style": plan["style"],
        "format": plan["format"],
        "state": row["state"],
        "link": row.get("permalink"),
        "last_synced": row.get("synced"),
        "issue": row.get("issue"),
        "instagram": {k: meta.get(k) for k in METRICS},
        "avg_watch_over_length": watch,
        "opt_in": events,
        "helpful_share_of_ratings": ratio(ratings[0], sum(ratings)) if None not in ratings else None,
        "matched_complete_per_reached_account": ratio(matched, meta.get("reach")),
        "delivered_per_reached_account": ratio(events.get("delivered") if events else None, meta.get("reach")),
        "complete_opened_per_reached_account": ratio(
            events.get("complete_opened") if events else None, meta.get("reach")
        ),
        "visits_per_reach": ratio(events.get("visit") if events else None, meta.get("reach")),
        "offers_per_preview": ratio(events.get("offer"), events.get("review")) if events else None,
        "saves_per_reach": ratio(meta.get("saved"), meta.get("reach")),
        "shares_per_reach": ratio(meta.get("shares"), meta.get("reach")),
        "mature": bool(
            launched
            and row.get("synced")
            and row["synced"] - launched >= 86400
            and now >= row["synced"]
            and (meta.get("reach") or 0) >= 100
            and watch is not None
        ),
    }


def diagnose(summaries, now):
    """Use the latest week of sufficiently observed posts to identify a bottleneck to test."""
    observed = [
        r
        for r in summaries
        if r["state"] == "published"
        and r["published"]
        and 0 <= now - r["published"] <= 7 * 86400
        and r["opt_in"] is not None
    ]
    if not observed:
        return {
            "observation": "No recent attributed campaign data available.",
            "test": "Establish a baseline before changing the closing line.",
            "action": None,
            "codes": [],
        }

    def total(kind):
        counts = [r["opt_in"].get(kind) for r in observed]
        return sum(counts) if counts and all(x is not None for x in counts) else None

    def finding(observation, test, action=None):
        return {"observation": observation, "test": test, "action": action, "codes": [r["code"] for r in observed]}

    visits, previews, offers = map(total, ("visit", "review", "offer"))
    submissions = [r["opt_in"].get("submitted") for r in observed if r["opt_in"].get("offer")]
    requested = sum(submissions) if submissions and None not in submissions else None
    rated = [
        r for r in observed if r["opt_in"].get("helped") is not None and r["opt_in"].get("missing") is not None
    ]
    helped = sum(r["opt_in"]["helped"] for r in rated)
    missing = sum(r["opt_in"]["missing"] for r in rated)
    if helped + missing >= 5 and missing >= helped:
        return finding(
            f"{missing} of {missing + helped} voluntary ratings said details were still missing.",
            "Review unresolved questions with willing staff before increasing promotion. Test the staff card for follow-up. Voluntary feedback can be biased.",
            "card",
        )
    if previews is not None and previews >= 8 and offers is not None and offers / previews < 0.2:
        return finding(
            f"{previews} previews led to {offers} call offers.",
            "Check participating locations, calling windows and the spending cap. Test the staff card while call access is limited.",
            "card",
        )
    if requested is not None and requested >= 6:
        finished = [r["opt_in"].get("response") for r in observed if r["opt_in"].get("offer")]
        if None not in finished and sum(finished) / requested < 0.4:
            return finding(
                f"Only {sum(finished)} of {requested} requests have a confirmed reply so far.",
                "Check pending calls, missed calls and staff declines before expanding. Try the carry-over feature as a fallback.",
                "carry",
            )
    if visits is not None and visits >= 10 and previews is not None and previews / visits < 0.4:
        return finding(
            f"{visits} code visits and {previews} question previews.",
            "Test a more specific reason to build questions. Inspect the landing page on a phone.",
            "next",
        )
    card, copy, share = map(total, ("card", "copy", "share"))
    if (
        previews is not None
        and previews >= 10
        and all(v is not None for v in (card, copy, share))
        and card + copy + share == 0
    ):
        return finding(
            f"{previews} previews with no recorded card, copy or share action.",
            "Test a closing line that demonstrates how to use the list at dinner. People might also read their questions directly.",
            "card",
        )
    if len(observed) >= 3 and all(r["mature"] for r in observed) and visits is not None and visits <= 2:
        reached = sum(r["instagram"]["reach"] for r in observed)
        return finding(
            f"{visits} optional visits from {len(observed)} clips with {reached} combined reach. Audiences may overlap.",
            "Test a more concrete use case and check the profile link. People may also skip the code.",
            "carry",
        )
    return finding(
        "There is no clear point of drop-off in the available counts.",
        "Keep measuring the full path. These counts may include repeat actions and requests still in progress.",
    )


def insights(rows, now=None):
    now = now or time.time()
    summaries = [summarize(r, now) for r in rows]
    diagnostic = diagnose(summaries, now)
    groups = defaultdict(list)
    for r in summaries:
        if r["mature"]:
            groups[r["style"]].append(r)
    eligible = {}
    for style, group in groups.items():
        if len(group) < 2 or len({r["format"] for r in group}) < 2:
            continue
        earned = [r["delivered_per_reached_account"] for r in group]
        complete = [r["complete_opened_per_reached_account"] for r in group]
        matched = [r["matched_complete_per_reached_account"] for r in group]
        eligible[style] = {
            "reels": len(group),
            "median_watch_ratio": round(median(r["avg_watch_over_length"] for r in group), 3),
            "median_delivered_per_reach": median(earned) if all(x is not None for x in earned) else None,
            "median_complete_opened_per_reach": median(complete) if all(x is not None for x in complete) else None,
            "median_matched_complete_per_reach": median(matched) if None not in matched else None,
            "codes": [r["code"] for r in group],
        }
    result = {
        "reels": summaries,
        "diagnosis": diagnostic,
        "cohorts": eligible,
        "suggestion": None,
        "replicate": None,
        "comparator": None,
        "evidence": [],
        "reason": "No comparable evidence yet. Vary openings and subjects. Require two hooks with two Reels each across formats, 100+ reached per Reel and a 24h follow-up.",
        "limits": "These comparisons cannot establish cause. Average watch includes replays. Optional codes can be shared or skipped. Counts describe events and can include repeat users. Missing means unavailable.",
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
        metric = "median_watch_ratio"
        for event in ("matched_complete", "complete_opened", "delivered"):
            candidate = "median_" + event + "_per_reach"
            measures = [v[candidate] for v in eligible.values()]
            events = sum(
                ((r["opt_in"] or {}).get(event) or 0) for r in summaries if r["mature"] and r["style"] in eligible
            )
            if None not in measures and max(measures) > 0 and events >= 6:
                metric = candidate
                break
        best = max(eligible, key=lambda s: eligible[s][metric])
        worst = min(eligible, key=lambda s: eligible[s][metric])
        gap = eligible[best][metric] - eligible[worst][metric]
        if gap >= (0.05 if metric == "median_watch_ratio" else 0.001):
            label = {
                "median_watch_ratio": "median watch time divided by clip length",
                "median_matched_complete_per_reach": "median opened complete replies with a matching phone record per reached account",
                "median_complete_opened_per_reach": "median opened complete replies per reached account",
                "median_delivered_per_reach": "median opened replies per reached account",
            }[metric]
            result.update(
                suggestion=best,
                comparator=worst,
                evidence=eligible[best]["codes"] + eligible[worst]["codes"],
                reason=f"Retest {best} against {worst}. The {label} was {eligible[best][metric]:.2%} vs {eligible[worst][metric]:.2%}. Rotate formats and times to see if the gap holds.",
            )
        else:
            result["reason"] = "Observed differences too small for a preference. Continue rotating hooks."
    return result
