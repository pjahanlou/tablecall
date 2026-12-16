"""Read-only operator dashboard. Deliberately separated from diner records."""

import html
import os
import secrets
from datetime import datetime

from fastapi import Depends, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from tablecall.calls import origin
from tablecall.store import ROOT, SF

from .evidence import evidence
from .instagram import Problem, read_setting
from .learning import insights
from .links import public_links
from .runtime import history, movie, publishing

security = HTTPBasic(auto_error=False)


def gate(credentials: HTTPBasicCredentials | None = Depends(security)):
    password = os.getenv("STUDIO_PASSWORD", "")
    if len(password) < 24 or (origin() and not origin().startswith("https://")):
        raise HTTPException(404)
    if (
        not credentials
        or not secrets.compare_digest(credentials.username.encode(), b"studio")
        or not secrets.compare_digest(credentials.password.encode(), password.encode())
    ):
        raise HTTPException(401, headers={"WWW-Authenticate": 'Basic realm="Tablecall Studio"'})


def h(v):
    return html.escape(str(v), quote=True)


def when(t):
    return datetime.fromtimestamp(int(t), SF).strftime("%b %d, %H:%M PT") if t else "Not observed"


def metric(k, x, unit=""):
    return f"<div><small>{h(k)}</small><strong>{h(x) if x is not None else '—'}{unit if x is not None else ''}</strong></div>"


def percentage(value):
    return "—" if value is None else f"{value:.1%}"


def performance(analysis):
    posts = [r for r in analysis["reels"] if r["state"] == "published" and r["published"]]
    observed = sum(1 for r in posts if r["last_synced"])
    measured = sum(1 for r in posts if r["mature"])
    drafts = sum(1 for r in analysis["reels"] if r["state"] == "ready")
    problems = sum(1 for r in analysis["reels"] if r["issue"])
    page = [
        f"""<div class="totals" aria-label="Recent campaign status">
        {metric("Drafts ready", drafts)}
        {metric("Platform posts", len(posts))}
        {metric("With Insights", observed)}
        {metric("With an issue", problems)}</div>"""
    ]
    if posts:
        page.append(f"""<h2>Attention and requests</h2>
            <p>{measured} of {len(posts)} posts have watch data at 24–32 hours and at least 100 accounts reached. The table uses latest totals. Public playback needs a separate check.</p>
            <div class="scroll" role="region" aria-label="Reel outcomes" tabindex="0"><table>
            <caption>Latest 21 posts · a dash means unavailable</caption>
            <thead><tr><th>Hook</th><th>Age at check</th><th>Reach</th><th>Watch / length</th><th>Previews</th><th>Offers</th><th>Requests</th><th>Opened</th><th>Matched &amp; complete</th></tr></thead><tbody>""")
        for r in posts[:21]:
            events = r["opt_in"] or {}
            age = None
            if r["last_synced"] and r["last_synced"] >= r["published"]:
                age = f"{(r['last_synced'] - r['published']) / 3600:.1f} h"
            values = [age, r["instagram"]["reach"], percentage(r["avg_watch_over_length"])]
            values.extend(events.get(k) for k in ("review", "offer", "submitted", "delivered", "matched_complete"))
            details = "".join(f"<td>{h(x) if x is not None else '—'}</td>" for x in values)
            page.append(
                f'<tr><th scope="row">{h(r["hook"])}<small>{h(r["code"])} · {h(r["format"])}</small></th>{details}</tr>'
            )
        page.append("</tbody></table></div>")
    if analysis["cohorts"]:
        page.append(
            '<h2>Opening styles</h2><p>Each post contributes its first qualifying check from 24 to 32 hours. The opening comparison excludes call outcomes for any Reel with a disputed phone record.</p><div class="cohort">'
        )
        for key, group in analysis["cohorts"].items():
            page.append(f"""<article><div class="label">{h(key)} · {group["reels"]} posts</div>
                <strong>{percentage(group["median_watch_ratio"])}</strong> median watch / length
                <p>Opened complete replies per reached account · {percentage(group["median_complete_opened_per_reach"])}</p>
                <p>With all call logs matched · {percentage(group["median_matched_complete_per_reach"])}</p>
                <details><summary>Included posts</summary><small>{h(", ".join(group["codes"]))}</small></details>
                </article>""")
        page.append("</div>")
    page.append("""<nav aria-label="Private reports">
        <a href="/studio/evidence.json" download>Download measures and decisions</a>
        <a href="/studio/links.json" download>Export public Reel links</a>
        </nav>""")
    return "".join(page)


def overview(store):
    rows = history(store)
    analysis = insights(rows)
    stamp = read_setting(store, "studio-beat")
    badge = read_setting(store, "studio-status") or "No worker run observed"
    content = [
        f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Tablecall Studio</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/studio/style.css"></head>
<body><main><header><div><img src="/phone.svg" alt=""> Tablecall <i>Studio</i></div><span>Publishing switch {"on" if publishing() else "off"}</span></header>
<section><p class="label">Pacific time &nbsp; / &nbsp; 08:15 · 12:15 · 17:15</p>
<h1>The daily cut.</h1><p>{h(badge)} &nbsp; · &nbsp; Last worker check &nbsp; {when(stamp)}</p></section>
<aside><h2>What to try next</h2><p>{h(analysis["reason"])}</p>
<p>{h(analysis["diagnosis"]["observation"])} {h(analysis["diagnosis"]["test"])}</p>
<small>{h(analysis["limits"])}</small></aside>"""
    ]
    content.append(performance(analysis))
    if not rows:
        content.append("<p>No batches yet. The first worker run prepares three videos.</p>")
    day = None
    for r, report in zip(rows[:30], analysis["reels"], strict=False):
        if day != r["day"]:
            if day:
                content.append("</div>")
            day = r["day"]
            content.append(f'<h2>{h(day)}</h2><div class="reels">')
        p = r["plan"]
        data = report["instagram"]
        events = report["opt_in"] or {}
        content.append(
            f"""<article><div class="label">{h(p["format"])} / {h(p["style"])} · {h(r["state"])}</div>"""
        )
        if movie(store, r).is_file():
            content.append(
                f"""<video controls playsinline preload="metadata" aria-label="{h(p["hook"])}" src="/studio/reels/{h(r["code"])}.mp4#t=0.5"></video>"""
            )
        content.append(f"""<h3>{h(p["hook"])}</h3>""")
        if p.get("story"):
            content.append(
                "<small>Example · " + h(p["story"]["food"]) + " / " + h(p["story"]["allergy"]) + "</small>"
            )
        content.append(f"""<p>{h(p["rationale"])}</p>""")
        if p.get("evidence"):
            content.append("<small>Based on " + h(", ".join(p["evidence"])) + "</small>")
        if r["issue"]:
            content.append("<p class='error'>" + h(r["issue"]) + "</p>")
        if report.get("withdrawn_reply"):
            content.append(
                "<p class='error'>A reply was withdrawn. This post’s call outcomes are excluded from comparisons.</p>"
            )
        if r["permalink"]:
            content.append(
                f"""<a target="_blank" rel="noreferrer" href="{h(r["permalink"])}">Instagram permalink ↗</a>"""
            )
        content.append('<div class="metrics">')
        for label, key in (("Views", "views"), ("Reach", "reach"), ("Saves", "saved"), ("Shares", "shares")):
            content.append(metric(label, data[key]))
        avg = data["ig_reels_avg_watch_time"]
        content.append(metric("Avg watch", round(avg / 1000, 2) if avg is not None else None, " s"))
        content.append(metric("Skip rate · API", data["reels_skip_rate"]))
        content.append(metric("Profile visits", data["profile_visits"]))
        content.append(metric("Follows", data["follows"]))
        content.append(metric("Link clicks · API", data["link_clicks"]))
        content.append(metric("Watch / length", percentage(report["avg_watch_over_length"])))
        content.append(metric("Visits / reach", percentage(report["visits_per_reach"])))
        for label, key in (
            ("Code visits", "visit"),
            ("Previews", "review"),
            ("Cards opened", "card"),
            ("Copies", "copy"),
            ("Shares of list", "share"),
            ("Call offers", "offer"),
            ("Requested", "submitted"),
            ("Staff replies", "response"),
            ("Reply opened", "delivered"),
            ("Complete opened", "complete_opened"),
            ("Phone log matched", "matched_opened"),
            ("Matched & complete", "matched_complete"),
            ("Rated helpful", "helped"),
            ("Details missing", "missing"),
        ):
            content.append(metric(label, events.get(key)))
        content.append(f"""</div><small>Last insights · {when(r["synced"])}</small>
          <details><summary>Caption · {h(r["code"].upper())}</summary><p class="caption">{h(p["caption"])}</p></details></article>""")
    if day:
        content.append("</div>")
    content.append(
        """<footer>A dash means unavailable. A reported 0 is an observed zero. Staff replies have at least one confirmed readback. Reply opened counts the first time a browser displays that result. Complete opened also requires an identified role and a confirmed reply to every question with no flagged ambiguity. Phone log matched counts opened replies with independently matched provider records. The log cannot verify kitchen practices. Ratings are optional. A link alone cannot establish public playback.</footer></main></body></html>"""
    )
    return "".join(content)


def install(app, store):
    @app.get("/studio", dependencies=[Depends(gate)])
    def dashboard():
        return HTMLResponse(overview(store))

    @app.get("/studio/evidence.json", dependencies=[Depends(gate)])
    def measures():
        return JSONResponse(
            evidence(store), headers={"Content-Disposition": 'attachment; filename="tablecall-evidence.json"'}
        )

    @app.get("/studio/links.json", dependencies=[Depends(gate)])
    def links():
        try:
            return JSONResponse(
                public_links(store), headers={"Content-Disposition": 'attachment; filename="tablecall-links.json"'}
            )
        except Problem:
            raise HTTPException(409, "Check publication details before exporting public links.") from None

    @app.get("/studio/style.css", dependencies=[Depends(gate)])
    def styles():
        return FileResponse(ROOT / "studio/style.css")

    @app.api_route("/studio/reels/{code}.mp4", methods=["GET", "HEAD"], dependencies=[Depends(gate)])
    def reel(code: str):
        with store.db() as c:
            r = c.execute("SELECT code FROM campaigns WHERE code=?", (code,)).fetchone()
        if not r or not movie(store, r).is_file():
            raise HTTPException(404)
        return FileResponse(movie(store, r), media_type="video/mp4")
