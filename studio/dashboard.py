"""Read-only operator dashboard. Deliberately separated from diner records."""

import html
import os
import secrets
from datetime import datetime

from fastapi import Depends, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from tablecall.calls import origin
from tablecall.store import ROOT, SF

from .instagram import read_setting
from .learning import insights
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
        events = r["events"] or {}
        content.append(
            f"""<article><div class="label">{h(p["format"])} / {h(p["style"])} · {h(r["state"])}</div>"""
        )
        if movie(store, r).is_file():
            content.append(
                f"""<video controls playsinline preload="metadata" aria-label="{h(p["hook"])}" src="/studio/reels/{h(r["code"])}.mp4#t=0.5"></video>"""
            )
        content.append(f"""<h3>{h(p["hook"])}</h3><p>{h(p["rationale"])}</p>""")
        if p.get("evidence"):
            content.append("<small>Based on " + h(", ".join(p["evidence"])) + "</small>")
        if r["issue"]:
            content.append("<p class='error'>" + h(r["issue"]) + "</p>")
        if r["permalink"]:
            content.append(
                f"""<a target="_blank" rel="noreferrer" href="{h(r["permalink"])}">Instagram permalink ↗</a>"""
            )
        content.append('<div class="metrics">')
        for label, key in (("Views", "views"), ("Reach", "reach"), ("Saves", "saved"), ("Shares", "shares")):
            content.append(metric(label, data[key]))
        avg = data["ig_reels_avg_watch_time"]
        content.append(metric("Avg watch", round(avg / 1000, 2) if avg is not None else None, " s"))
        content.append(metric("Skip rate", data["reels_skip_rate"], "%"))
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
        ):
            content.append(metric(label, events.get(key)))
        content.append(f"""</div><small>Last insights · {when(r["synced"])}</small>
          <details><summary>Caption · {h(r["code"].upper())}</summary><p class="caption">{h(p["caption"])}</p></details></article>""")
    if day:
        content.append("</div>")
    content.append(
        """<footer>A dash means unavailable. A reported 0 is an observed zero. Staff replies have at least one confirmed readback. Reply opened counts the first time a browser displays that result. Complete opened also requires an identified role and a confirmed reply to every question with no flagged ambiguity. A link alone cannot establish public playback.</footer></main></body></html>"""
    )
    return "".join(content)


def install(app, store):
    @app.get("/studio", dependencies=[Depends(gate)])
    def dashboard():
        return HTMLResponse(overview(store))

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
