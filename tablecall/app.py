"""Diner API. All mutations are same-origin and protected by a custom header plus a strict, opaque cookie."""

import asyncio
import contextlib
import hmac
import json
import re
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from . import calls, partners, records
from .followups import EXAMPLES, published_example
from .questions import Approval, Preview, Selection, eligible, questions, window
from .store import ALLERGENS, DONE, PLACES, ROOT, TTL, Store, count


def current():
    return int(time.time())


def checked(condition, message="This request is unavailable.", status=400):
    if not condition:
        raise HTTPException(status, message)


def cookie_name():
    return "__Host-tablecall" if calls.origin() else "tc"


def session_id(store, request):
    raw = request.cookies.get(cookie_name(), "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{30}\.[a-f0-9]{64}", raw):
        return None
    token, signature = raw.split(".")
    return token if hmac.compare_digest(store.digest("browser", token), signature) else None


def visitor(store, request):
    token = session_id(store, request)
    checked(token, "Please enable cookies and refresh.", 401)
    return store.digest("owner", token)


def public_result(store, row):
    p = store.unpack(row)
    disputed = bool(p.get("provider_disputed"))
    finished = row["status"] in ("answered", "inconclusive") and not disputed
    fields = (
        "dish",
        "location",
        "scope",
        "allergens",
        "role",
        "consent",
        "started",
        "number",
        "source",
        "verified",
        "provider_status",
        "provider_checked",
        "provider_seconds",
        "provider_disputed",
        "withdrawn_at",
        "feedback",
    )
    result = {k: p[k] for k in fields if k in p}
    if not finished:
        result.pop("role", None)
        result.pop("consent", None)
    result.update({k: row[k] for k in ("id", "place", "status", "created", "due", "changed")})
    if disputed and row["status"] != "withdrawn":
        result["status"] = "failed"
    result["expires"] = row["created"] + TTL
    result["seen"] = bool(row["accessed"])
    if p.get("sid"):
        result["reference"] = p["sid"][-10:].upper()
    result["questions"] = []
    for q in p["questions"]:
        # Never expose unconfirmed transcripts, confidence, private consent notes, or provider IDs.
        fields = (
            ("question", "topic", "reason", "confirmed", "text", "unclear")
            if finished and q.get("confirmed")
            else ("question", "topic", "reason")
            if finished
            else ("question", "topic")
        )
        result["questions"].append({k: q[k] for k in fields if k in q})
    return result


def availability(store, c, s, now):
    r = c.execute("SELECT * FROM restaurants WHERE place=?", (s.place,)).fetchone()
    if not calls.registered(store, r) or r["expires"] <= now:
        return None, None, "This location hasn’t been verified for calls. You can still copy your questions."
    if not calls.capacity(c):
        return None, None, "Calling is paused. You can still copy your questions."
    if not eligible(r, s):
        return (
            None,
            None,
            "Choose a listed dish or the whole kitchen for a call. You can copy questions for any dish.",
        )
    if calls.busy(c, s.place, now):
        return None, None, "We limit calls to one a day per restaurant. Try another day."
    due = window(r, now)
    if not due:
        return None, None, "There’s no agreed call time in the next 24 hours."
    return r, due, None


def sign(store, owner, s, r, due, expires):
    return store.digest(
        "review",
        owner,
        s.model_dump(),
        questions(s),
        calls.location(s.place),
        r["source"],
        calls.introduction(s.place, len(s.topics)),
        r["number"],
        r["verified"],
        due,
        expires,
    )


def create_app(store=None, run_worker=True):
    store = store or Store()

    async def worker():
        last = 0
        while True:
            try:
                now = current()
                if now - last > 60:
                    await asyncio.to_thread(store.cleanup, now)
                    with store.db(True) as c:
                        c.execute("INSERT OR REPLACE INTO runtime VALUES('pulse',?)", (str(now),))
                    last = now
                await asyncio.to_thread(calls.dial, store)
            except Exception as e:
                # Avoid logging request bodies or provider URLs.
                print("Worker fault:", type(e).__name__, flush=True)
            await asyncio.sleep(3)

    async def match_records():
        # Keep outbound provider reads independent of the dial queue and signed turn callbacks.
        while True:
            if calls.enabled():
                try:
                    await asyncio.to_thread(records.reconcile, store, automatic=True)
                except Exception as exc:
                    print("Phone log check:", type(exc).__name__, flush=True)
            await asyncio.sleep(15)

    @asynccontextmanager
    async def lifespan(app):
        store.cleanup(current())
        tasks = [asyncio.create_task(worker()), asyncio.create_task(match_records())] if run_worker else []
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            for task in tasks:
                with contextlib.suppress(asyncio.CancelledError):
                    await task

    app = FastAPI(title="Tablecall", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    from studio.dashboard import install

    install(app, store)
    dist = ROOT / "web" / "dist"

    @app.middleware("http")
    async def guard(request: Request, call_next):
        path = request.url.path
        if request.method not in ("GET", "HEAD"):
            length = request.headers.get("content-length", "")
            if not length.isdigit() or len(length) > 6 or int(length) > 16384:
                return Response(status_code=413)
            if path.startswith("/api/") and (
                request.headers.get("x-tablecall") != "1"
                or request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none")
                or (calls.origin() and request.headers.get("origin") not in (None, calls.origin()))
            ):
                return Response(status_code=403)
        result = await call_next(request)
        result.headers.update(
            {
                "Content-Security-Policy": "default-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; form-action 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "X-Frame-Options": "DENY",
                "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
                "Cache-Control": "public, max-age=604800, immutable"
                if path.startswith("/assets/")
                else "no-store",
            }
        )
        if calls.origin():
            result.headers["Strict-Transport-Security"] = "max-age=31536000"
        return result

    @app.exception_handler(RequestValidationError)
    async def validation_error(req, exc):
        if req.url.path == "/api/partner":
            return JSONResponse({"detail": "Check your private invitation link and try again."}, 422)
        return JSONResponse(
            {
                "detail": "Please check your selections. Use a short dish name with letters only, no personal details."
            },
            422,
        )

    @app.get("/health")
    def health():
        with store.db() as c:
            beat = c.execute("SELECT value FROM runtime WHERE key='pulse'").fetchone()
        ok = bool(beat and current() - int(beat[0]) < 130) or not run_worker
        return JSONResponse({"worker": ok, "places": len(PLACES)}, 200 if ok else 503)

    @app.post("/api/partner")
    def invitation(choice: partners.Choice):
        try:
            return partners.choose(store, choice, current())
        except ValueError as err:
            raise HTTPException(409, str(err)) from None

    @app.get("/api/bootstrap")
    def bootstrap(request: Request, response: Response):
        session = session_id(store, request) or store.id()
        response.set_cookie(
            cookie_name(),
            session + "." + store.digest("browser", session),
            httponly=True,
            secure=bool(calls.origin()),
            samesite="strict",
            max_age=TTL * 2,
        )
        now = current()
        with store.db() as c:
            entries = {
                r["place"]: r
                for r in c.execute("SELECT * FROM restaurants WHERE expires>? AND optout=0", (now,))
                if calls.registered(store, r)
            }
            can = calls.capacity(c)
            places = []
            for place, p in PLACES.items():
                r = entries.get(place)
                due = window(r, now) if can and r and not calls.busy(c, place, now) else None
                places.append(
                    dict(
                        p,
                        id=place,
                        verified=r["verified"] if r else None,
                        available=due,
                        dishes=json.loads(r["dishes"]) if r else [],
                    )
                )
        places.sort(key=lambda p: not p["available"])
        return dict(places=places, allergens=ALLERGENS, examples=EXAMPLES)

    def attributed(c, code, owner):
        if not code:
            return None
        enrolled = c.execute(
            "SELECT 1 FROM throttles WHERE key=? AND expire>?",
            (store.digest("rate", "visit" + code + owner), current()),
        ).fetchone()
        if not enrolled:
            return None
        active = c.execute("SELECT 1 FROM campaigns WHERE code=? AND published IS NOT NULL", (code,)).fetchone()
        return code if active else None

    @app.post("/api/review")
    def review(preview: Preview, request: Request):
        selection = Selection.model_validate(preview.model_dump(exclude={"code"}))
        owner = visitor(store, request)
        checked(store.limit("review" + owner, 60, 600), "Please slow down and try again in a moment.", 429)
        now = current()
        result = dict(questions=questions(selection), token=None, due=None)
        with store.db(True) as c:
            r, due, error = availability(store, c, selection, now)
            code = attributed(c, preview.code, owner)
            count(c, code, "review")
            if not error:
                count(c, code, "offer")
            if error:
                return dict(result, reason=error)
            exp = now + 600
            token = f"{due}.{exp}." + sign(store, owner, selection, r, due, exp)
            result.update(token=token, due=due, source=r["source"], number=r["number"], verified=r["verified"])
            result["opening"] = calls.introduction(selection.place, len(selection.topics)).replace("|", "")
            return result

    @app.post("/api/requests")
    def submit(approval: Approval, request: Request):
        owner = visitor(store, request)
        s = Selection.model_validate(approval.model_dump(exclude={"consent", "token", "code"}))
        now = current()
        token = approval.token
        checked(re.fullmatch(r"\d{10}\.\d{10}\.[a-f0-9]{64}", token), "Please review your questions again.")
        due, exp, proof = token.split(".")
        due, exp = int(due), int(exp)
        checked(store.limit("submit" + owner, 10, 3600), "Too many attempts. Try later.", 429)
        with store.db(True) as c:
            already = c.execute(
                "SELECT * FROM requests WHERE owner=? AND confirmation=?", (owner, token)
            ).fetchone()
            if already:
                return public_result(store, already)
            r, actual, error = availability(store, c, s, now)
            checked(
                r
                and exp > now
                and actual <= max(due, now)
                and hmac.compare_digest(sign(store, owner, s, r, due, exp), proof),
                error or "Details changed. Review your questions again.",
                409,
            )
            checked(
                c.execute(
                    "SELECT count(*) FROM requests WHERE owner=? AND created>?", (owner, now - 86400)
                ).fetchone()[0]
                < 3,
                "Daily request limit reached.",
                429,
            )
            p = dict(
                **s.model_dump(),
                location=calls.location(s.place),
                questions=questions(s),
                opening=calls.introduction(s.place, len(s.topics)),
                number=r["number"],
                source=r["source"],
                verified=r["verified"],
            )
            code = attributed(c, approval.code, owner)
            key = store.id()
            c.execute(
                """INSERT INTO requests (id,owner,place,status,created,changed,due,payload,confirmation,campaign)
                VALUES(?,?,?,'queued',?,?,?,?,?,?)""",
                (key, owner, s.place, now, now, actual, store.pack(p), token, code),
            )
            count(c, code, "submitted")
            return public_result(store, c.execute("SELECT * FROM requests WHERE id=?", (key,)).fetchone())

    @app.get("/api/requests")
    def requests(request: Request):
        owner = visitor(store, request)
        with store.db() as c:
            return [
                public_result(store, r)
                for r in c.execute(
                    "SELECT * FROM requests WHERE owner=? AND created>? ORDER BY created DESC",
                    (owner, current() - TTL),
                )
            ]

    @app.post("/api/requests/{key}/{action}")
    def update(key: str, action: str, request: Request):
        owner = visitor(store, request)
        with store.db(True) as c:
            row = c.execute(
                "SELECT * FROM requests WHERE id=? AND owner=? AND created>?", (key, owner, current() - TTL)
            ).fetchone()
            checked(row, "Request not found.", 404)
            if action == "cancel":
                checked(row["status"] == "queued", "This call is already in progress.", 409)
                c.execute("UPDATE requests SET status='cancelled',changed=? WHERE id=?", (current(), key))
            elif action == "delete":
                checked(row["status"] in DONE, "Cancel or finish the call first.", 409)
                c.execute("DELETE FROM requests WHERE id=?", (key,))
            elif action in ("helped", "missing"):
                payload = store.unpack(row)
                checked(
                    row["accessed"] and records.visible_reply(row, payload), "Please open the reply first.", 409
                )
                checked(payload.get("feedback", action) == action, "You’ve already sent feedback.", 409)
                if not payload.get("feedback"):
                    payload["feedback"] = action
                    c.execute("UPDATE requests SET payload=? WHERE id=?", (store.pack(payload), key))
                    count(c, row["campaign"], action)
            elif action == "acknowledge-withdrawal":
                checked(row["status"] == "withdrawn", "No withdrawal to acknowledge.", 409)
                c.execute("UPDATE requests SET accessed=coalesce(accessed,?) WHERE id=?", (current(), key))
            elif action == "seen":
                # A late view of an older copy must never clear a new withdrawal alert.
                checked(row["status"] != "withdrawn", "This reply was withdrawn. Refresh for details.", 409)
                if row["status"] in DONE and not row["accessed"]:
                    c.execute("UPDATE requests SET accessed=? WHERE id=?", (current(), key))
                    payload = store.unpack(row)
                    if records.visible_reply(row, payload):
                        count(c, row["campaign"], "delivered")
                        if row["status"] == "answered":
                            count(c, row["campaign"], "complete_opened")
                        records.credit_log(c, row, payload, opening=True)
                        c.execute("UPDATE requests SET payload=? WHERE id=?", (store.pack(payload), key))
            else:
                raise HTTPException(404)
        return {"ok": True}

    @app.post("/api/reel/{code}")
    def join(code: str, request: Request):
        owner = visitor(store, request)
        checked(store.limit("reel" + owner, 30, 3600), "Please try later.", 429)
        with store.db() as c:
            row = c.execute(
                """SELECT plan FROM campaigns WHERE code=? AND state='published'
                   AND published IS NOT NULL AND permalink IS NOT NULL""",
                (code,),
            ).fetchone()
            checked(row, "Check the code on the Reel.", 404)
            example = published_example(json.loads(row["plan"]))
        if store.limit("visit" + code + owner, 1, 86400):
            with store.db(True) as c:
                count(c, code, "visit")
        return {"ok": True, "example": example}

    @app.get("/api/reels")
    def public_reels():
        # Never offer unreleased artwork, draft names or non-public codes.
        with store.db() as c:
            items = c.execute("""SELECT code,plan FROM campaigns WHERE state='published'
               AND published IS NOT NULL AND permalink IS NOT NULL ORDER BY published DESC LIMIT 6""").fetchall()
        return [{"code": r["code"], "hook": json.loads(r["plan"])["hook"]} for r in items]

    @app.post("/api/reel/{code}/use/{kind}")
    def use(code: str, kind: str, request: Request):
        owner = visitor(store, request)
        checked(kind in ("copy", "share", "card"), "Unknown event", 404)
        checked(store.limit("use" + owner, 60, 3600), "Please try later.", 429)
        with store.db(True) as c:
            checked(attributed(c, code, owner), "Attribution unavailable.", 404)
            count(c, code, kind)
        return {"ok": True}

    @app.post("/voice/{key}/{event}")
    async def voice(key: str, event: str, request: Request):
        params = calls.valid_form(
            request.url.path, await request.body(), request.headers.get("X-Twilio-Signature")
        )
        checked(params, "Invalid signature.", 403)
        return Response(
            await run_in_threadpool(calls.handle, store, key, event, params), media_type="application/xml"
        )

    @app.api_route("/media/{token}.mp4", methods=["GET", "HEAD"])
    def video(token: str):
        checked(re.fullmatch("[A-Za-z0-9_-]{30}", token), "Missing.", 404)
        with store.db() as c:
            job = c.execute(
                "SELECT code FROM campaigns WHERE token=? AND media_until>?", (token, current())
            ).fetchone()
        checked(job, "Missing.", 404)
        return FileResponse(store.path / "media" / (job["code"] + ".mp4"), media_type="video/mp4")

    @app.get("/")
    @app.get("/partner")
    @app.get("/ig")
    @app.get("/privacy")
    @app.get("/r/{code}")
    def index():
        return FileResponse(dist / "index.html")

    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=False), name="web")
    return app
