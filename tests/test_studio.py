"""Local contracts only. Synthetic statistics are isolated, never counted in pilot reports."""

import hashlib
import os
import time
from datetime import date, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from studio import instagram as ig
from studio import runtime as rt
from studio.film import art, frame
from studio.learning import insights
from studio.library import IDS, SUBJECTS, plan
from tablecall.app import create_app
from tablecall.store import DAY, SF

DAY1 = "2026-12-16"
CLOCK = int(datetime(2026, 12, 16, 8, 15, tzinfo=SF).timestamp())


def test_calendar():
    rows = []
    for i in range(120):
        day = (date.fromisoformat(DAY1) + timedelta(days=i)).isoformat()
        batch = plan(day, rows)
        assert len({p["format"] for p in batch}) == len({p["style"] for p in batch}) == 3
        assert len({p["hook"] for p in batch}) == 3
        assert len({p["subject"] for p in batch}) == 3
        assert not {r["plan"]["subject"] for r in rows[-21:]} & {p["subject"] for p in batch}
        for p in batch:
            assert p["code"].upper() in p["caption"] and "guarantee" in p["caption"]
            rows.append(dict(day=day, code=p["code"], plan=p, state="ready"))
    assert len({r["code"] for r in rows}) == 360
    assert insights(rows)["suggestion"] is None
    assert all(
        r["opt_in"] is None and all(m is None for m in r["instagram"].values()) for r in insights(rows)["reels"]
    )


def test_assets_and_typesetting():
    assert len(SUBJECTS) == len(set(IDS))
    for i, s in enumerate(SUBJECTS):
        assert art(s.image, 40)
        for kind in ["allergy", "dish"]:
            assert art("screens/" + IDS[i] + "-" + kind, 80)
    for p in plan(DAY1, []):
        for i in range(6):
            assert frame(p, i * 3 + 0.5).size == (1080, 1920)


def test_evidence():
    # Numeric test inputs exercise selection thresholds, never reported as results.
    rows = []
    for i in range(4):
        p = plan(DAY1, [])[0].copy()
        p.update(style=["pressure", "checklist"][i // 2], format=["field", "ticket"][i % 2])
        rows.append(
            dict(
                code="test" + str(i),
                day=DAY1,
                state="published",
                published=1,
                synced=DAY + 1,
                plan=p,
                metrics={"reach": 101, "views": 0, "ig_reels_avg_watch_time": 2000 if i < 2 else 9500},
                events={"visit": 0, "delivered": 0},
            )
        )
    assert insights(rows[:3])["suggestion"] is None
    x = insights(rows)
    assert x["suggestion"] == "checklist" and len(x["evidence"]) == 4
    assert x["reels"][0]["instagram"]["views"] == 0 and x["reels"][0]["instagram"]["shares"] is None
    assert any(r["evidence"] and r["style"] == "checklist" for r in plan("2026-12-17", rows))
    rows[0]["events"]["delivered"] = 3
    rows[1]["events"]["delivered"] = 3
    assert insights(rows)["suggestion"] == "pressure"
    rows[0]["metrics"]["reach"] = 0
    assert insights(rows)["suggestion"] is None
    assert insights(rows)["reels"][0]["delivered_per_reached_account"] is None


def ready(store):
    rt.ensure(store, DAY1)
    for r in rt.history(store):
        f = rt.movie(store, r)
        f.parent.mkdir(exist_ok=True)
        f.write_bytes(b"test boundary")
        rt.update(store, r["code"], state="ready", checksum=hashlib.sha256(f.read_bytes()).hexdigest())
    return rt.history(store)[0]


class GraphContract:
    posts = 0

    def preflight(self, url):
        assert url.startswith("https://tablecall.invalid/media/")

    def container(self, url, caption):
        assert "optional code" in caption
        return "12345"

    def status(self, container):
        return "FINISHED"

    def publish(self, c):
        self.posts += 1
        raise ig.Problem("ambiguous timeout")

    def reconcile(self, k):
        return "45678"

    def details(self, mid, code):
        return "https://www.instagram.com/reel/test-only/", CLOCK

    def metrics(self, mid):
        return {"views": 0}


def test_crash_around_publish(store, monkeypatch):
    g = GraphContract()
    k = ready(store)["code"]
    rt.sync(store, g, CLOCK)
    assert rt.history(store)[0]["state"] == "ready"
    for key, val in {
        "PUBLISH_ENABLED": "yes",
        "PUBLIC_ORIGIN": "https://tablecall.invalid",
        "BIO_LINK_CONFIRMED": "https://tablecall.invalid/ig",
    }.items():
        monkeypatch.setenv(key, val)
    rt.sync(store, g, CLOCK - 1)
    assert rt.history(store)[0]["state"] == "ready"
    rt.sync(store, g, CLOCK)
    assert rt.history(store)[0]["state"] == "processing"
    rt.sync(store, g, CLOCK + 60)
    r = rt.history(store)[0]
    assert r["state"] == "sending" and r["issue"] and g.posts == 1
    rt.update(store, k, changed=CLOCK)
    for j in range(3):
        rt.sync(store, g, CLOCK + 901 + j)
    r = rt.history(store)[0]
    assert r["permalink"] and r["state"] == "published" and r["metrics"]["views"] == 0
    assert g.posts == 1 and rt.history(store)[1]["state"] == "ready"
    assert not r["token"]


def test_no_credentials_still_creates(store, monkeypatch):
    monkeypatch.setattr("studio.film.render", lambda p, f: "unit-test")
    rt.tick(store, CLOCK)
    rt.tick(store, CLOCK + 50)
    assert len(rt.history(store)) == 3
    rt.tick(store, CLOCK + DAY)
    assert len(rt.history(store)) == 6 and all(r["state"] == "ready" for r in rt.history(store))
    with rt.exclusive(store), pytest.raises(ig.Problem), rt.exclusive(store):
        pass


def test_graph_account_and_metric_contract(store, monkeypatch):
    for k, v in {
        "IG_USER_ID": "12003",
        "IG_USERNAME": "tablecall_test",
        "IG_ACCESS_TOKEN": "test-provider-token",
    }.items():
        monkeypatch.setenv(k, v)

    def request(method, url, **kwargs):
        assert kwargs["headers"]["Authorization"] == "Bearer test-provider-token"
        if url.endswith("/me"):
            return httpx.Response(200, json={"user_id": "12003", "username": "tablecall_test"})
        assert method == "GET" and url.endswith("/10100/insights")
        keys = kwargs["params"]["metric"].split(",")
        if "reels_skip_rate" in keys:
            return httpx.Response(400, json={"error": {"code": 100}})
        return httpx.Response(200, json={"data": [{"name": k, "values": [{"value": 0}]} for k in keys]})

    monkeypatch.setattr(httpx, "request", request)
    g = ig.Instagram(store)
    metrics = g.metrics("10100")
    assert metrics["views"] == 0 and "reels_skip_rate" not in metrics
    assert os.environ["IG_ACCESS_TOKEN"] not in ig.read_setting(store, "ig-token")
    monkeypatch.setenv("IG_USERNAME", "tablecall_other")
    with pytest.raises(ig.Problem):
        ig.Instagram(store)
    with pytest.raises(ig.Problem):
        ig.clean_link("https://wrong.invalid/reel/a/")


def test_media_privacy(store, monkeypatch):
    r = ready(store)
    c = TestClient(create_app(store, False))
    assert c.get("/studio").status_code == 404
    assert c.get("/studio/reels/" + r["code"] + ".mp4").status_code == 404
    passwd = store.id()
    monkeypatch.setenv("STUDIO_PASSWORD", passwd)
    assert c.get("/studio").status_code == 401
    page = c.get("/studio", auth=("studio", passwd))
    assert page.status_code == 200 and "Last insights" in page.text and "—" in page.text
    assert c.get("/media/" + r["code"] + ".mp4").status_code == 404
    token = store.id()
    rt.update(store, r["code"], token=token, media_until=int(time.time()) + 180)
    url = "/media/" + token + ".mp4"
    assert c.get(url, headers={"Range": "bytes=0-4"}).status_code == 206
    assert c.head(url).is_success
    rt.update(store, r["code"], media_until=0)
    assert c.get(url).status_code == 404


def test_single_day_informs_retest_without_winner():
    rows = []
    for i, p in enumerate(plan(DAY1, [])):
        rows.append(
            dict(
                code=p["code"],
                day=DAY1,
                state="published",
                published=10,
                synced=3600,
                plan=p,
                metrics={"reach": 31, "ig_reels_avg_watch_time": 2000 * (i + 1)},
                events=None,
            )
        )
    signal = insights(rows, 3700)
    assert signal["suggestion"] is None and signal["replicate"] == rows[2]["plan"]["style"]
    batch = plan("2026-12-17", rows)
    assert len([r for r in batch if r["evidence"]]) == 2
    assert not {p["subject"] for p in batch} & {r["plan"]["subject"] for r in rows}
    assert next(p for p in batch if p["style"] == signal["replicate"])["format"] != rows[2]["plan"]["format"]


def test_diagnosis_needs_real_opportunities_and_shifts_one_closing_line():
    now = int(time.time())
    rows = []
    for p in plan(DAY1, []):
        rows.append(
            dict(
                code=p["code"],
                day=DAY1,
                state="published",
                published=now - DAY - 3,
                synced=now - 2,
                plan=p,
                metrics={"reach": 150, "ig_reels_avg_watch_time": 8000},
                events={
                    "review": 5,
                    "offer": 0,
                    "visit": 5,
                    "submitted": None,
                    "response": None,
                    "delivered": None,
                },
            )
        )
    result = insights(rows, now)
    assert result["diagnosis"]["action"] == "card"
    assert result["suggestion"] is None and "15 previews" in result["diagnosis"]["observation"]
    batch = plan("2026-12-17", rows)
    revised = [r for r in batch if r["action"] != "build"]
    assert len(revised) == 1 and revised[0]["action"] == "card" and len(revised[0]["evidence"]) == 3
    assert all(r["delivered_per_reached_account"] is None for r in result["reels"])
    for r in rows:
        r["events"] = None
    assert insights(rows, now)["diagnosis"]["action"] is None


def test_reel_selection_and_guide_actions_are_opt_in(store):
    r = ready(store)
    client = TestClient(create_app(store, False), headers={"X-Tablecall": "1"})
    client.get("/api/bootstrap")
    assert client.get("/api/reels").json() == []
    code = r["code"]
    rt.update(
        store,
        code,
        state="published",
        published=int(time.time()),
        permalink="https://www.instagram.com/reel/test-only/",
    )
    public = client.get("/api/reels").json()
    assert public == [{"code": code, "hook": r["plan"]["hook"]}]
    url = "/api/reel/" + code
    assert client.post(url + "/use/card", json={}).status_code == 404
    assert client.post(url, json={}).is_success
    for event in ("card", "copy", "share"):
        assert client.post(url + "/use/" + event, json={}).is_success
        assert rt.history(store)[0]["events"][event] == 1
    assert client.post(url + "/use/delivered", json={}).status_code == 404
    assert rt.history(store)[0]["events"]["delivered"] is None


def test_offline_phrases_cover_the_editorial_library():
    import json

    from studio import narration

    assert set(narration.phrases()) == set(narration.index())
    assert (
        json.loads(narration.INDEX.read_text())["sha256"]
        == hashlib.sha256(narration.AUDIO.read_bytes()).hexdigest()
    )
    for p in plan(DAY1, []):
        samples = narration.voiceover(p, 48000)
        assert len(samples) == 48000 * 18


def test_no_idle_api_polling_and_priority_sync(store, monkeypatch):
    r = ready(store)
    ig.setting(store, "studio-identity", str(CLOCK))
    assert not rt.needs_graph(store, CLOCK + 1, False)
    assert rt.needs_graph(store, CLOCK + 3600, False)
    assert rt.needs_graph(store, CLOCK + 1, True)
    for key, val in {
        "PUBLISH_ENABLED": "yes",
        "PUBLIC_ORIGIN": "https://tablecall.invalid",
        "BIO_LINK_CONFIRMED": "https://tablecall.invalid/ig",
    }.items():
        monkeypatch.setenv(key, val)
    assert rt.needs_graph(store, CLOCK, False)
    rt.update(store, r["code"], state="published", published=CLOCK, synced=CLOCK)
    assert not rt.needs_graph(store, CLOCK + 45, False)
    assert rt.due_for_insights(rt.history(store)[0], CLOCK + 4 * 3600)
    assert not rt.due_for_insights(rt.history(store)[0], CLOCK + 32 * DAY)


def test_account_outage_still_produces_local_drafts(store, monkeypatch):
    monkeypatch.setattr(rt, "configured", lambda: True)
    monkeypatch.setattr(rt, "Instagram", lambda *_: (_ for _ in ()).throw(ig.Problem("offline")))
    monkeypatch.setattr("studio.film.render", lambda *_: "unit-check")
    with pytest.raises(ig.Problem):
        rt.tick(store, CLOCK)
    rows = rt.history(store)
    assert len(rows) == 3 and all(r["state"] == "ready" for r in rows)
    assert ig.read_setting(store, "studio-beat") == str(CLOCK)
