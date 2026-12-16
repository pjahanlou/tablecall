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


def checkpoints(row, now):
    """Pin comparisons to the first usable sample in each age band. Never substitute later counts."""
    result = {"first": None, "day": None}
    start = row.get("published")
    if not start or row.get("state") != "published":
        return result
    samples = row.get("windows")
    if samples is None:
        samples = [{"at": row.get("synced"), "metrics": row.get("metrics"), "events": row.get("events")}]
    for sample in samples:
        at = sample.get("at")
        if not at or at > now:
            continue
        age = (at - start) / 3600
        name = "day" if 24 <= age < 32 else "first" if 4 <= age < 8 else None
        if not name or result[name] is not None:
            continue
        meta = sample.get("metrics") or {}
        watch = ratio(meta.get("ig_reels_avg_watch_time"), row["plan"]["seconds"] * 1000)
        reach = meta.get("reach")
        if watch is None or (reach or 0) < (100 if name == "day" else 30):
            continue
        totals = {} if row.get("log_conflict") or row.get("withdrawn_reply") else sample.get("events") or {}
        matched = (
            totals.get("matched_complete") if totals.get("matched_opened") == totals.get("delivered") else None
        )
        result[name] = {
            "observed_at": at,
            "age_hours": round(age, 2),
            "reach": reach,
            "avg_watch_over_length": watch,
            "delivered": totals.get("delivered"),
            "complete_opened": totals.get("complete_opened"),
            "matched_complete": matched,
        }
    return result


def summarize(row, now):
    meta = row.get("metrics") or {}
    plan = row["plan"]
    launched = row.get("published")
    events = row.get("events") if launched else None
    if events and (row.get("log_conflict") or row.get("withdrawn_reply")):
        events = {
            **events,
            **{
                k: None
                for k in (
                    "delivered",
                    "complete_opened",
                    "matched_opened",
                    "matched_complete",
                    "helped",
                    "missing",
                )
            },
        }
    ratings = (events or {}).get("helped"), (events or {}).get("missing")
    matched = (
        events.get("matched_complete")
        if events and events.get("matched_opened") == events.get("delivered")
        else None
    )
    watch = ratio(meta.get("ig_reels_avg_watch_time"), plan["seconds"] * 1000)
    windows = checkpoints(row, now)
    return {
        "code": row["code"],
        "day": row["day"],
        "published": launched,
        "hook": plan["hook"],
        "story": plan.get("story"),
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
        "call_log_conflict": bool(row.get("log_conflict")) if launched else None,
        "withdrawn_reply": bool(row.get("withdrawn_reply")) if launched else None,
        "comparisons": windows,
        "mature": windows["day"] is not None,
    }


def diagnose(summaries, now):
    """Use the latest week of sufficiently observed posts to identify a bottleneck to test."""
    observed = [
        r
        for r in summaries
        if r["state"] == "published"
        and not r.get("withdrawn_reply")
        and not r.get("call_log_conflict")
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
    mature = [r for r in observed if r["mature"] and r["opt_in"].get("visit") is not None]
    visits = sum(r["opt_in"]["visit"] for r in mature)
    if len(mature) >= 3 and visits <= 2:
        reached = sum(r["comparisons"]["day"]["reach"] for r in mature)
        return finding(
            f"{visits} optional visits to date for {len(mature)} clips with {reached} combined first-day reach. Audiences may overlap.",
            "Test a more concrete use case and check the profile link. People may also skip the code.",
            "carry",
        ) | {"codes": [r["code"] for r in mature]}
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
        samples = [r["comparisons"]["day"] for r in group]

        def rates(event):
            return [ratio(v[event], v["reach"]) for v in samples]

        earned = rates("delivered")
        complete = rates("complete_opened")
        matched = rates("matched_complete")
        eligible[style] = {
            "reels": len(group),
            "median_watch_ratio": round(median(r["avg_watch_over_length"] for r in samples), 3),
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
        "reason": "No comparable evidence yet. Vary openings and subjects. Require two hooks with two Reels each across formats, 100+ reached per Reel and a check 24–32 hours after each post.",
        "limits": "Hooks use the first qualifying observation at 4–8 or 24–32 hours. Latest totals can differ. These comparisons cannot establish cause. Average watch includes replays. Optional codes can be shared or skipped. Counts describe events and can include repeat users. Missing means unavailable.",
    }
    # Small first-day differences can direct replication, never a declaration of a winner.
    early = [r for r in summaries if r["comparisons"]["first"]]
    cohort = sorted(early, key=lambda s: s["published"], reverse=True)[:6]
    first = defaultdict(list)
    for post in cohort:
        first[post["style"]].append(post["comparisons"]["first"]["avg_watch_over_length"])
    if len(eligible) < 2 and len(first) >= 3:
        scores = {style: median(values) for style, values in first.items()}
        best, low = max(scores, key=scores.get), min(scores, key=scores.get)
        if round(scores[best] - scores[low], 5) >= 0.05:
            result.update(
                replicate=best,
                comparator=low,
                evidence=[r["code"] for r in cohort if r["style"] in (best, low)],
                reason=f"Small sample at 4–8 hours. Test {best} and {low} in different formats. Median watch relative to length was {scores[best]:.0%} vs {scores[low]:.0%}. No winner yet.",
            )
    if len(eligible) >= 2:
        metric = "median_watch_ratio"
        for event in ("matched_complete", "complete_opened", "delivered"):
            candidate = "median_" + event + "_per_reach"
            measures = [v[candidate] for v in eligible.values()]
            events = sum(
                (r["comparisons"]["day"][event] or 0) for r in summaries if r["mature"] and r["style"] in eligible
            )
            if None not in measures and max(measures) > 0 and events >= 6:
                metric = candidate
                break
        best = max(eligible, key=lambda s: eligible[s][metric])
        worst = min(eligible, key=lambda s: eligible[s][metric])
        gap = eligible[best][metric] - eligible[worst][metric]
        if round(gap, 6) >= (0.05 if metric == "median_watch_ratio" else 0.001):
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
                reason=f"Retest {best} against {worst}. At 24–32 hours the {label} was {eligible[best][metric]:.2%} vs {eligible[worst][metric]:.2%}. Rotate formats and times to see if the gap holds.",
            )
        else:
            result["reason"] = "Observed differences too small for a preference. Continue rotating hooks."
    return result
