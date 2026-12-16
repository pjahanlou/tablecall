"""Local single-host Studio. A file lock, durable states and a never-retry publish boundary survive restarts."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import time
from contextlib import contextmanager
from datetime import datetime, timedelta

from tablecall.calls import origin
from tablecall.store import DAY, SF, Store

from .instagram import Instagram, Problem, configured, read_setting, setting
from .library import plan

EVENTS = (
    "visit",
    "review",
    "copy",
    "share",
    "card",
    "offer",
    "submitted",
    "response",
    "answered",
    "unanswered",
    "inconclusive",
    "declined",
    "failed",
    "delivered",
    "complete_opened",
    "matched_opened",
    "matched_complete",
    "helped",
    "missing",
    "withdrawn",
)


def funnel(plan, counts):
    events = {k: counts.get(k, 0) for k in EVENTS}
    if not (events["offer"] or events["submitted"]):
        # No known opportunity to request a call. Do not count a provider outage as conversion failure.
        for kind in set(events) - {"review", "offer", "visit", "card", "copy", "share"}:
            events[kind] = None
    if plan.get("version", 1) < 2:
        for kind in ("card", "copy", "share", "complete_opened"):
            events[kind] = None
    if plan.get("measurement", 0) < 3:
        for kind in ("matched_opened", "matched_complete", "helped", "missing"):
            events[kind] = None
    if not events["delivered"]:
        events["helped"] = events["missing"] = None
    elif not events["matched_opened"]:
        # A receipt can open before its carrier log is available.
        events["matched_opened"] = events["matched_complete"] = None
    return events


def history(store):
    with store.db() as c:
        rows = [dict(v) for v in c.execute("SELECT * FROM campaigns ORDER BY day DESC,slot LIMIT 270")]
        retention = c.execute("SELECT value FROM runtime WHERE key='metrics-cutoff'").fetchone()
        cutoff = int(retention[0]) if retention else 0
        counts, samples = {}, {}
        for v in c.execute("SELECT code,kind,sum(n) n FROM events GROUP BY code,kind"):
            counts.setdefault(v["code"], {})[v["kind"]] = v["n"]
        # Only retain the two comparison windows in memory. The export can read every observation.
        for v in c.execute("""SELECT o.* FROM observations o JOIN campaigns c ON c.code=o.code
            WHERE o.observed-c.published BETWEEN 14400 AND 28799
               OR o.observed-c.published BETWEEN 86400 AND 115199 ORDER BY o.observed"""):
            data = json.loads(v["metrics"])
            raw = data.pop("_counts", None)
            events = {k: raw.get(k) for k in EVENTS} if isinstance(raw, dict) else None
            samples.setdefault(v["code"], []).append(dict(at=v["observed"], metrics=data, events=events))
    for r in rows:
        r["plan"] = json.loads(r["plan"])
        r["metrics"] = json.loads(r["metrics"]) if r["metrics"] else None
        code = r["code"]
        totals = counts.get(code, {})
        in_scope = r["published"] and r["published"] > cutoff
        r["events"] = funnel(r["plan"], totals) if in_scope else None
        r["log_conflict"] = bool(totals.get("disputed"))
        r["withdrawn_reply"] = bool(totals.get("withdrawn"))
        r["windows"] = samples.get(code, []) if in_scope else []
    return rows


def ensure(store, day):
    with store.db() as c:
        if c.execute("SELECT 1 FROM campaigns WHERE day=?", (day,)).fetchone():
            return
    batch = plan(day, history(store))
    with store.db(True) as c:
        for p in batch:
            c.execute(
                "INSERT INTO campaigns(code,day,slot,plan,state,changed) VALUES(?,?,?,?,'planned',?)",
                (p["code"], day, p["slot"], json.dumps(p), int(time.time())),
            )


def update(store, key, **fields):
    fields.setdefault("changed", int(time.time()))
    with store.db(True) as c:
        if not c.execute(
            "UPDATE campaigns SET " + ",".join(k + "=?" for k in fields) + " WHERE code=?", [*fields.values(), key]
        ).rowcount:
            raise RuntimeError("Missing campaign")


def movie(store, r):
    return store.path / "media" / (r["code"] + ".mp4")


def prepare(store, day):
    from .film import render

    ensure(store, day)
    failed = []
    for r in history(store):
        if r["day"] != day or r["state"] not in ("planned", "rendering", "render_error"):
            continue
        code = r["code"]
        update(store, code, state="rendering")
        try:
            sha = render(r["plan"], movie(store, r))
            update(store, code, state="ready", checksum=sha, issue=None)
        except Exception as exc:
            update(store, code, state="render_error", issue="Encode failed: " + type(exc).__name__)
            failed.append(code)
    if failed:
        raise Problem("Could not render " + ", ".join(failed) + ". Other slots were processed.")


def publishing():
    return (
        os.getenv("PUBLISH_ENABLED") == "yes"
        and os.getenv("BIO_LINK_CONFIRMED") == origin() + "/ig"
        and origin().startswith("https://")
    )


def due_for_insights(r, now):
    if r["state"] != "published" or not r["published"]:
        return False
    age = now - r["published"]
    period = 4 * 3600 if age < DAY * 3 else DAY
    return 0 <= age <= 30 * DAY and (not r["synced"] or now - r["synced"] >= period)


def needs_graph(store, now, launch):
    """Don't wake the remote account every 45 seconds just to check the local clock."""
    last = read_setting(store, "studio-identity")
    if launch or not last or now - int(last) >= 3600:
        return True
    local = datetime.fromtimestamp(now, SF)
    rows = history(store)
    latest = max([r["published"] or 0 for r in rows] + [0])
    for r in rows:
        if r["issue"] and now - r["changed"] < 900:
            continue
        if r["state"] in ("sending", "checking") or due_for_insights(r, now):
            return True
        if publishing() and (
            r["state"] == "processing"
            or (
                r["state"] == "ready"
                and r["day"] == local.date().isoformat()
                and now - latest >= 90 * 60
                and (local.hour, local.minute) >= ((8, 12, 17)[r["slot"]], 15)
            )
        ):
            return True
    return False


def advance(store, g, r, now):
    k = r["code"]
    state = r["state"]
    if state == "ready":
        media = movie(store, r)
        if not media.is_file() or hashlib.sha256(media.read_bytes()).hexdigest() != r["checksum"]:
            raise Problem("Movie checksum changed")
        token = store.id()
        update(store, k, token=token, media_until=now + 3600)
        url = origin() + "/media/" + token + ".mp4"
        g.preflight(url)
        # Creating a container does not publish. Stale pre-publication containers may safely expire.
        container = g.container(url, r["plan"]["caption"])
        update(store, k, container=container, state="processing", issue=None)
    elif state == "processing":
        status = g.status(r["container"])
        if status == "FINISHED":
            update(store, k, state="sending", issue=None)
            mid = g.publish(r["container"])
            update(store, k, state="checking", media_id=mid)
        elif status == "PUBLISHED":
            update(store, k, state="sending")
        elif status in ("ERROR", "EXPIRED"):
            update(store, k, state="blocked", issue="Container " + status.lower())
    elif state == "sending":
        # The previous POST might have succeeded. Never call media_publish twice.
        mid = g.reconcile(k)
        update(store, k, state="checking", media_id=mid)
    elif state == "checking":
        link, created = g.details(r["media_id"], k)
        update(
            store, k, state="published", permalink=link, published=created, media_until=0, token=None, issue=None
        )
    elif state == "published":
        data = g.metrics(r["media_id"])
        with store.db(True) as c:
            counts = dict(c.execute("SELECT kind,sum(n) FROM events WHERE code=? GROUP BY kind", (k,)))
            sample = dict(data, _counts=funnel(r["plan"], counts))
            c.execute("INSERT OR REPLACE INTO observations VALUES(?,?,?)", (k, now, json.dumps(sample)))
            c.execute(
                "UPDATE campaigns SET metrics=?,synced=?,issue=NULL,changed=? WHERE code=?",
                (json.dumps(data), now, now, k),
            )


def sync(store, g, now, launch=False):
    today = datetime.fromtimestamp(now, SF)
    rows = history(store)
    latest = max([r["published"] or 0 for r in rows] + [0])
    outstanding = any(r["state"] in ("sending", "checking", "processing") for r in rows)
    for r in rows:
        if r["issue"] and now - r["changed"] < 900:
            continue
        if r["state"] == "published":
            if not due_for_insights(r, now):
                continue
        elif r["state"] == "ready":
            if not publishing() or r["day"] != today.date().isoformat() or outstanding:
                continue
            if not launch and (
                (today.hour, today.minute) < ((8, 12, 17)[r["slot"]], 15) or now - latest < 90 * 60
            ):
                continue
            outstanding = True
        elif r["state"] == "processing":
            if not publishing():
                continue
            if r["day"] != today.date().isoformat():
                update(store, r["code"], state="blocked", issue="Expired daily slot. Check container manually.")
                continue
        elif r["state"] not in ("sending", "checking"):
            continue
        try:
            advance(store, g, r, now)
        except Problem as exc:
            update(store, r["code"], issue=str(exc))
            if "API 4" in str(exc) or "API 190" in str(exc) or "429" in str(exc):
                raise


@contextmanager
def exclusive(store):
    with (store.path / "studio.lock").open("w") as f:
        try:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Problem("Studio already running") from None
        yield


def tick(store, now=None, launch=False):
    now = now or int(time.time())
    date = datetime.fromtimestamp(now, SF).date()
    day = date.isoformat()
    available = configured()
    try:
        if available and needs_graph(store, now, launch):
            g = Instagram(store, now)
            setting(store, "studio-identity", str(now))
            sync(store, g, now, launch)
    finally:
        # A provider outage must not stop daily creative production.
        try:
            prepare(store, day)
        finally:
            for r in history(store):
                if r["day"] < (date - timedelta(days=7)).isoformat() and (r["media_until"] or 0) < now:
                    movie(store, r).unlink(missing_ok=True)
            setting(store, "studio-beat", str(now))
    setting(
        store, "studio-status", "Instagram identity checked" if available else "Draft only · Instagram unavailable"
    )


def serve():
    store = Store()
    with exclusive(store):
        while True:
            try:
                tick(store)
                delay = 45
            except Exception as e:
                issue = str(e) if isinstance(e, Problem) else type(e).__name__
                setting(store, "studio-status", issue)
                print("Studio retry scheduled:", issue, flush=True)
                delay = 900
            time.sleep(delay)
