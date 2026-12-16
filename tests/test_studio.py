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
        assert sum(p["format"] == "screen" for p in batch) == 1
        assert len({p["hook"] for p in batch}) == 3
        assert len({p["subject"] for p in batch}) == 3
        assert not {r["plan"]["subject"] for r in rows[-21:]} & {p["subject"] for p in batch}
        for p in batch:
            assert p["code"].upper() in p["caption"] and "guarantee" in p["caption"]
            rows.append(dict(day=day, code=p["code"], plan=p, state="ready"))
    assert len({r["code"] for r in rows}) == 360
    assert {r["plan"]["format"] for r in rows} == {"field", "ticket", "screen", "counter", "pantry"}
    assert all(
        sum(r["plan"]["format"] == fmt for r in rows) >= 60 for fmt in ("field", "ticket", "counter", "pantry")
    )
    assert insights(rows)["suggestion"] is None
    assert all(
        r["opt_in"] is None and all(m is None for m in r["instagram"].values()) for r in insights(rows)["reels"]
    )


def test_all_story_editions_fit_their_shot_narration_and_caption():
    from studio.angles import ANGLES
    from studio.film import positions
    from studio.kitchen import icon
    from studio.library import FORMATS, HOOKS, allergy_screen, hook_for, stories, story
    from studio.narration import script
    from tablecall.store import ALLERGENS

    assert set(IDS) == set(ANGLES)
    assert all(len(editions) == 3 for editions in ANGLES.values())
    catalog = list(stories())
    assert len(catalog) == len({(s.food, s.avoid) for _, _, s in catalog}) == 108
    assert len({s.first for _, _, s in catalog}) == len({s.second for _, _, s in catalog}) == 108
    assert len({hook_for(s, h) for _, _, s in catalog for h in HOOKS}) == 432
    for i, edition, s in catalog:
        assert s.avoid in ALLERGENS
        assert s.first.endswith("?") and s.second.endswith("?")
        key = allergy_screen(i, edition)
        assert "chip" in positions()[key]
        if key in IDS:
            assert SUBJECTS[IDS.index(key)].avoid == s.avoid
        else:
            assert key == "select-" + s.avoid.lower().replace(" ", "-")
        assert art(f"screens/{key}-allergy", 100)
        for j in (0, 1):
            assert icon(IDS[i], j, 80, 17, edition).size == (80, 64)
        for fmt in FORMATS:
            lines = script(dict(subject=i, edition=edition, hook=s.hook, format=fmt))
            pos = 3 if fmt == "screen" else 2
            assert lines[pos : pos + 2] == (s.first, s.second)
    with pytest.raises(ValueError):
        story(0, 4)


def test_story_rotation_and_old_plans_across_the_retained_window():
    from studio.library import story
    from studio.narration import script

    rows = []
    for day_index in range(180):
        day = (date.fromisoformat(DAY1) + timedelta(days=day_index)).isoformat()
        batch = plan(day, rows[-270:])
        for p in batch:
            if day_index < 4:
                # Existing approved plans keep the source, captions and opening they had at creation.
                assert p.pop("edition") == 0
                del p["round_offset"]
                del p["story"]
            s = story(p["subject"], p.get("edition", 0))
            assert s.first in p["caption"] and s.second in p["caption"]
            if day_index >= 4:
                assert p["story"] == {"food": s.food, "allergy": s.avoid, "questions": [s.first, s.second]}
            assert script(p)[0] == p["hook"] and p["evidence"] == []
            rows.append(dict(day=day, code=p["code"], plan=p, state="ready"))
        if (day_index + 1) % 9 == 0:
            assert len({r["plan"]["subject"] for r in rows[-27:]}) == 27
        if (day_index + 1) % 36 == 0:
            assert len({(r["plan"]["subject"], r["plan"].get("edition", 0)) for r in rows[-108:]}) == 108
    assert len({r["plan"]["hook"] for r in rows[:108]}) == 108
    assert len({r["plan"]["hook"] for r in rows[:270]}) > 260


def test_pantry_motion_has_an_audible_score_and_matching_questions(tmp_path):
    import wave

    from studio.library import story
    from studio.narration import script
    from studio.sound import make_score

    s = story(0, 1)
    p = dict(plan(DAY1, [])[0], format="pantry", edition=1, hook=s.hook)
    assert script(p)[2:4] == (s.first, s.second)
    for i in range(6):
        assert frame(p, i * 3 + 0.02).tobytes() != frame(p, i * 3 + 1.4).tobytes()
    wav = tmp_path / "tin.wav"
    make_score(p, wav)
    with wave.open(str(wav), "rb") as audio:
        assert audio.getnframes() == 48000 * 18 and audio.getnchannels() == 2


def test_assets_and_typesetting():
    assert len(SUBJECTS) == len(set(IDS))
    for i, s in enumerate(SUBJECTS):
        assert art(s.image, 40)
        for kind in ["allergy", "dish"]:
            assert art("screens/" + IDS[i] + "-" + kind, 80)
    for p in plan(DAY1, []):
        for i in range(6):
            assert frame(p, i * 3 + 0.5).size == (1080, 1920)


def test_counter_art_and_sound_are_tied_to_the_questions(tmp_path):
    import wave

    from studio.narration import script
    from studio.sound import make_score

    p = dict(plan(DAY1, [])[0], format="counter")
    assert script(p)[2:4] == (SUBJECTS[p["subject"]].first, SUBJECTS[p["subject"]].second)
    for i in range(6):
        assert frame(p, i * 3 + 0.01).tobytes() != frame(p, i * 3 + 1.5).tobytes()
    wav = tmp_path / "counter.wav"
    make_score(p, wav)
    with wave.open(str(wav), "rb") as file:
        assert file.getnframes() == 48000 * 18 and file.getnchannels() == 2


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


def test_observed_windows_pin_reach_and_aggregate_outcomes(store):
    # Test-only rows. Make sure a later customer event never goes into an earlier comparison.
    from studio.evidence import evidence

    key = ready(store)["code"]
    published = int(time.time()) - 3 * DAY
    rt.update(store, key, state="published", media_id="12345", published=published)

    class Graph:
        reach = 112

        def metrics(self, _):
            return {"reach": self.reach, "ig_reels_avg_watch_time": 9000}

    graph = Graph()
    inserted = published + DAY
    with store.db(True) as c:
        for kind in ("offer", "submitted", "delivered", "complete_opened", "matched_opened", "matched_complete"):
            c.execute("INSERT INTO events VALUES (?,?,date('now'),1)", (key, kind))
    rt.advance(store, graph, rt.history(store)[0], inserted)
    with store.db(True) as c:
        c.execute("UPDATE events SET n=2 WHERE code=?", (key,))
    graph.reach = 800
    rt.advance(store, graph, rt.history(store)[0], published + 2 * DAY)
    sample = evidence(store)["reels"][0]
    assert sample["instagram"]["reach"] == 800
    assert sample["opt_in"]["delivered"] == 2
    assert sample["comparisons"]["day"]["reach"] == 112
    assert sample["comparisons"]["day"]["matched_complete"] == 1
    assert sample["samples"][0]["opt_in_at_check"]["delivered"] == 1
    with store.db(True) as c:
        c.execute("INSERT INTO events VALUES (?,'disputed',date('now'),1)", (key,))
    sample = evidence(store)["reels"][0]
    assert sample["call_log_conflict"]
    assert sample["comparisons"]["day"]["matched_complete"] is None
    assert sample["comparisons"]["day"]["delivered"] is None
    assert sample["comparisons"]["day"]["reach"] == 112
    assert sample["comparisons"]["first"] is None
    store.cleanup(inserted + 181 * DAY)
    assert not evidence(store)["reels"][0]["samples"]
    assert evidence(store)["reels"][0]["opt_in"] is None


def test_age_boundaries_and_new_posts_do_not_mask_low_visits():
    now = int(time.time())
    rows = []
    for p in plan(DAY1, []):
        rows.append(
            dict(
                code=p["code"],
                day=DAY1,
                state="published",
                published=now - 2 * DAY,
                synced=now - DAY,
                plan=p,
                metrics={"reach": 100, "ig_reels_avg_watch_time": 5400},
                events={"visit": 0, "review": 0, "offer": 0},
            )
        )
    recent = dict(rows[0], code="fresh", published=now - 900, synced=now, events={"visit": 3})
    result = insights([*rows, recent], now)
    assert result["diagnosis"]["action"] == "carry"
    assert "fresh" not in result["diagnosis"]["codes"]
    assert result["reels"][-1]["comparisons"] == {"first": None, "day": None}
    for age in [0, 3.99, 8, 23, 32, 35, 49]:
        r = dict(recent, published=now - int(age * 3600))
        assert insights([r], now)["reels"][0]["comparisons"] == {"first": None, "day": None}
    for age, key in [(4, "first"), (7.9, "first"), (24, "day"), (31.9, "day")]:
        r = dict(recent, published=now - int(age * 3600))
        assert insights([r], now)["reels"][0]["comparisons"][key]["age_hours"] == age
        assert insights([r], now - 10)["reels"][0]["comparisons"][key] is None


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
            return httpx.Response(
                200, json={"user_id": "12003", "username": "tablecall_test", "account_type": "BUSINESS"}
            )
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
                synced=14420,
                plan=p,
                metrics={"reach": 31, "ig_reels_avg_watch_time": 2000 * (i + 1)},
                events=None,
            )
        )
    signal = insights(rows, 14500)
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


def test_public_export_excludes_private_material(store, monkeypatch):
    import json

    from studio.links import public_links, validate
    from studio.verify import verify

    r = ready(store)
    assert public_links(store) == {"username": None, "reels": []}
    assert verify(manifest=public_links(store))["checks"] == []
    ig.setting(store, "studio-public-name", "tablecall_test")
    rt.update(
        store,
        r["code"],
        state="published",
        media_id="10056",
        permalink="https://www.instagram.com/reel/test-only/?private=value",
        published=CLOCK,
        token="do-not-export",
    )
    manifest = public_links(store)
    assert len(manifest["reels"]) == 1 and manifest["username"] == "tablecall_test"
    serialized = json.dumps(manifest)
    for word in ("private", "do-not-export", "caption", "token", "events", "plan"):
        assert word not in serialized
    row = manifest["reels"][0]
    for dst in (
        "https://example.invalid/reel/aaa/",
        "http://www.instagram.com/reel/aaa",
        "https://www.instagram.com:443/reel/a/",
        "https://www.instagram.com/post/b/",
    ):
        with pytest.raises(ig.Problem):
            validate(dict(manifest, reels=[dict(row, permalink=dst)]))
    with pytest.raises(ig.Problem, match="Duplicated"):
        validate(
            dict(
                manifest,
                reels=[
                    row,
                    dict(row, permalink="https://instagram.com/p/test-only", code="other-99", media_id="10876"),
                ],
            )
        )
    with pytest.raises(ig.Problem):
        validate(dict(manifest, reels=[dict(row, token="private")]))


def test_only_one_verified_professional_profile_per_volume(monkeypatch, store):
    for k, v in {"IG_USERNAME": "tablecall_test", "IG_USER_ID": "12121", "IG_ACCESS_TOKEN": "test-first"}.items():
        monkeypatch.setenv(k, v)

    def account(method, url, **kwargs):
        assert url.endswith("/me")
        return httpx.Response(200, json=dict(user_id="12121", username="tablecall_test", account_type=kind))

    monkeypatch.setattr(httpx, "request", account)
    kind = "PERSONAL"
    with pytest.raises(ig.Problem, match="professional"):
        ig.Instagram(store)
    assert not ig.read_setting(store, "ig-token")
    kind = "BUSINESS"
    ig.Instagram(store)
    token = ig.read_setting(store, "ig-token")
    monkeypatch.setenv("IG_USERNAME", "tablecall_alt")
    monkeypatch.setenv("IG_ACCESS_TOKEN", "test-other")
    with pytest.raises(ig.Problem, match="another"):
        ig.Instagram(store)
    assert token == ig.read_setting(store, "ig-token")


def test_independent_render_slots_recover(store, monkeypatch):
    from studio import film

    made = []

    def render(plan, path):
        made.append(plan["slot"])
        if len(made) == 1:
            raise ValueError("private error")
        return "checksum-placeholder"

    monkeypatch.setattr(film, "render", render)
    with pytest.raises(ig.Problem, match="Other slots"):
        rt.prepare(store, DAY1)
    rows = rt.history(store)
    assert [r["state"] for r in rows] == ["render_error", "ready", "ready"]
    assert "private" not in str(rows)
    rt.prepare(store, DAY1)
    assert made == [0, 1, 2, 0]
    assert all(r["state"] == "ready" and not r["issue"] for r in rt.history(store))


def test_bad_insight_values_do_not_become_observations(monkeypatch):
    g = object.__new__(ig.Instagram)

    def invalid(*a, **kw):
        return {
            "data": [
                {"name": key, "values": [{"value": v}]}
                for key, v in (
                    ("views", False),
                    ("saved", float("nan")),
                    ("shares", float("inf")),
                    ("reach", 0),
                    ("comments", -1),
                )
            ]
        }

    monkeypatch.setattr(g, "_call", invalid)
    assert g.metrics("12121") == {"reach": 0}


def test_voluntary_ratings_and_no_outcome_without_a_real_denominator():
    now = int(time.time())
    draft = plan(DAY1, [])[0]
    row = dict(
        code="fixture",
        day=DAY1,
        state="published",
        published=now - 30,
        plan=draft,
        metrics={"reach": 100},
        events={"helped": 0, "missing": 0, "delivered": 6, "matched_opened": 2, "matched_complete": 1},
    )
    result = insights([row], now)
    assert result["reels"][0]["helpful_share_of_ratings"] is None
    assert result["reels"][0]["matched_complete_per_reached_account"] is None
    row["events"].update(helped=1, missing=4, matched_opened=6)
    result = insights([row], now)
    assert result["reels"][0]["helpful_share_of_ratings"] == 0.2
    assert result["reels"][0]["matched_complete_per_reached_account"] == 0.01
    assert "voluntary" in result["diagnosis"]["observation"]
    assert result["diagnosis"]["action"] == "card"


def test_illustration_coverage_and_subtitles():
    from studio.export import subtitles
    from studio.kitchen import GUIDES, icon
    from studio.narration import script

    assert set(GUIDES) == set(IDS)
    for name in GUIDES:
        for i in range(2):
            icon_frame = icon(name, i, 184, 4)
            assert icon_frame.getbbox() and icon_frame.mode == "RGBA"
    for p in plan(DAY1, []):
        assert p["version"] == 3
        vtt = subtitles(p)
        assert vtt.count("-->") == 6 and vtt.startswith("WEBVTT")
        assert all(line in vtt for line in script(p))
        assert "00:00:18.000" in vtt


def test_protected_export_retains_samples_without_private_fields(store, monkeypatch):
    import json

    r = ready(store)
    code = r["code"]
    passwd = store.id()
    secret = store.id()
    ig.setting(store, "studio-public-name", "tablecall_test")
    monkeypatch.setenv("STUDIO_PASSWORD", passwd)
    rt.update(
        store,
        code,
        state="published",
        published=CLOCK,
        media_id="23100",
        permalink="https://www.instagram.com/reel/test-fixture/",
        token=secret,
    )
    ig.setting(store, "other", secret)
    with store.db(True) as db:
        db.execute(
            "INSERT INTO observations VALUES (?,?,?)",
            (code, CLOCK + 7200, json.dumps({"views": 0, "unused": secret})),
        )
        db.execute("INSERT INTO events VALUES (?,?,date('now'),?)", (code, "private", 71))
    client = TestClient(create_app(store, False))
    for url in ("/studio/links.json", "/studio/evidence.json"):
        assert client.get(url).status_code == 401
        response = client.get(url, auth=("studio", passwd))
        assert response.status_code == 200 and "attachment" in response.headers["content-disposition"]
        assert "no-store" in response.headers["cache-control"]
        assert passwd not in response.text and secret not in response.text
    values = response.json()["reels"][0]
    sample = values["samples"][0]
    assert sample["hours_since_publication"] == 2
    assert sample["values"]["reach"] is None and sample["values"]["views"] == 0
    assert "private" not in (values["counted_events_by_utc_day"] or {})
    assert "Attention and requests" in client.get("/studio", auth=("studio", passwd)).text


def test_export_protects_existing_output_and_incomplete_batches(store, tmp_path):
    from studio.export import package

    with pytest.raises(ig.Problem, match="new export"):
        package(store, DAY1, tmp_path)
    with pytest.raises(ig.Problem, match="finished encodes"):
        package(store, DAY1, tmp_path / "new-export")


def test_instagram_login_disclosure_and_single_publish_path(store, monkeypatch):
    for k, v in {
        "IG_USERNAME": "tablecall_test",
        "IG_USER_ID": "12121",
        "IG_ACCESS_TOKEN": "test-profile",
        "PUBLIC_ORIGIN": "https://tablecall.invalid",
    }.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("IG_VERSION", raising=False)
    monkeypatch.delenv("IG_PUBLISH_EDGE", raising=False)
    sent = []

    def api(method, url, **kw):
        if method == "GET":
            assert url == "https://graph.instagram.com/v27.0/me"
            return httpx.Response(
                200,
                json={
                    "user_id": "12121",
                    "username": "tablecall_test",
                    "account_type": "CREATOR",
                    "website": "https://different.invalid/ig",
                },
            )
        sent.append((url, kw["data"]))
        return httpx.Response(200, json={"id": "65432"})

    monkeypatch.setattr(httpx, "request", api)
    g = ig.Instagram(store)
    with pytest.raises(ig.Problem, match="website"):
        g.preflight("https://tablecall.invalid/media/movie.mp4")
    assert sent == []
    mid = g.container("https://tablecall.invalid/media/movie.mp4", "test")
    assert g.publish(mid) == "65432"
    assert len(sent) == 2 and sent[0][0].endswith("/12121/media")
    assert sent[0][1]["is_ai_generated"] == "true"
    assert sent[1] == ("https://graph.instagram.com/v27.0/12121/mediapublish", {"creation_id": mid})
    monkeypatch.setenv("IG_PUBLISH_EDGE", "unexpected")
    with pytest.raises(ig.Problem, match="publishing path"):
        ig.Instagram(store)
    assert len(sent) == 2
