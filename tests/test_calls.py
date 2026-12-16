"""Synthetic, reserved 555 lines and signed fixtures. These are NOT evidence of restaurant interactions."""

import json
import os
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import httpx
import pytest
from fastapi.testclient import TestClient
from twilio.request_validator import RequestValidator

from tablecall import app, calls, ops
from tablecall.questions import window
from tablecall.store import DAY, PLACES, SF, TTL

SITE = "https://tablecall.invalid"
PLACE = next(iter(PLACES))
TO = "+14155550100"
FROM = "+14155550102"
SID = "CA" + "1" * 32
NOW = int(datetime(2026, 12, 15, 14, 15, tzinfo=SF).timestamp())
POST = {"X-Tablecall": "1"}
PICK = {
    "place": PLACE,
    "scope": "dish",
    "dish": "Test tacos",
    "allergens": ["Peanuts", "Tree nuts"],
    "topics": ["ingredients", "accommodations", "cross_contact"],
}


def client(store):
    c = TestClient(app.create_app(store, False), base_url=SITE, headers=POST)
    assert c.get("/api/bootstrap").is_success
    return c


@pytest.fixture
def live(store, monkeypatch):
    monkeypatch.setitem(PLACES, PLACE, dict(PLACES[PLACE], name="Test kitchen", street="Test location"))
    for k, v in dict(
        PUBLIC_ORIGIN=SITE,
        TWILIO_ACCOUNT_SID="AC" + "2" * 32,
        TWILIO_AUTH_TOKEN="test-only",
        TWILIO_FROM=FROM,
        CALLS_ENABLED="yes",
        CALL_LIMIT="1",
    ).items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(app, "current", lambda: NOW)
    original = calls.handle
    monkeypatch.setattr(
        calls, "handle", lambda store, key, event, params: original(store, key, event, params, NOW + 25)
    )
    with store.db(True) as c:
        c.execute(
            "INSERT INTO restaurants VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (
                PLACE,
                TO,
                SITE,
                calls.permission_for(store, PLACE, TO, SITE, "test reference"),
                NOW - 60,
                NOW + DAY,
                780,
                960,
                "0123456",
                0,
                json.dumps(["Test tacos"]),
            ),
        )
    # No real network even if the implementation changes.
    monkeypatch.setattr(
        httpx, "post", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("real network disabled"))
    )
    return client(store)


def queue(c):
    r = c.post("/api/review", json=PICK)
    assert r.status_code == 200, r.text
    assert r.json()["token"]
    submit = {**PICK, "token": r.json()["token"], "consent": True}
    r = c.post("/api/requests", json=submit)
    assert r.status_code == 200, r.text
    assert c.post("/api/requests", json=submit).json()["id"] == r.json()["id"]
    return r.json()["id"]


def hook(c, key, event, **kw):
    path = f"/voice/{key}/{event}"
    fields = dict({"AccountSid": os.environ["TWILIO_ACCOUNT_SID"], "CallSid": SID, "To": TO, "From": FROM}, **kw)
    signed = RequestValidator(os.environ["TWILIO_AUTH_TOKEN"]).compute_signature(SITE + path, fields)
    response = c.post(path, headers={"X-Twilio-Signature": signed}, data=fields)
    assert response.status_code == 200, response.text
    return ET.fromstring(response.content)


def turn(c, key, n, s, confidence="0.96"):
    return hook(c, key, "turn-" + str(n), SpeechResult=s, Confidence=confidence)


def begin(c, store):
    key = queue(c)
    assert calls.reserve(store, NOW) == (key, TO)
    assert not calls.reserve(store, NOW)
    assert c.post("/voice/" + key + "/start", data={"To": TO}).status_code == 403
    assert hook(c, key, "start", To=FROM).find("Hangup") is not None
    initial = hook(c, key, "start")
    assert initial.find("Gather").get("input") == "dtmf"
    text = initial.find("Say").text
    assert "automated" in text and "transcribe" in text and "peanuts" not in text
    return key


def start(c, store):
    key = begin(c, store)
    x = hook(c, key, "turn-1", Digits="1")
    assert "speech" in x.find("Gather").get("input")
    x = turn(c, key, 2, "kitchen")
    assert "Test tacos" in x.find("Gather/Say").text
    return key


def test_preview_only(store):
    c = client(store)
    assert len(c.get("/api/bootstrap").json()["places"]) == 100
    assert c.post("/api/review", json=PICK).json()["token"] is None
    assert c.post("/api/requests", json={**PICK, "consent": True, "token": "invented"}).status_code == 400
    assert c.get("/api/requests").json() == []
    assert c.post("/api/review", headers={"Sec-Fetch-Site": "cross-site"}, json=PICK).status_code == 403
    assert c.post("/api/review", json={**PICK, "dish": "<Say>Hi!</Say>"}).status_code == 422
    assert c.post("/api/review", json={**PICK, "dish": "X" * 20000}).status_code == 413
    assert c.post("/api/review", json={**PICK, "phone": FROM}).status_code == 422


def test_consent_scope(live, store):
    c = live
    token = c.post("/api/review", json=PICK).json()["token"]
    base = {**PICK, "token": token, "consent": True}
    assert c.post("/api/requests", json={**base, "consent": False}).status_code == 422
    assert c.post("/api/requests", json={**base, "topics": ["fryer"]}).status_code == 409
    assert c.post("/api/review", json={**PICK, "dish": "unreviewed"}).json()["token"] is None
    assert client(store).post("/api/requests", json=base).status_code == 409
    assert c.post("/api/requests", headers={"Origin": "https://elsewhere.invalid"}, json=base).status_code == 403
    key = queue(c)
    assert c.post(f"/api/requests/{key}/cancel", json={}).is_success
    assert not calls.reserve(store, NOW)


def test_receipt_and_delivery(live, store):
    c = live
    key = start(c, store)
    phrases = ("test keywords peanuts and tree nuts", "test keyword substitute", "test keyword utensils")
    for i in range(3):
        n = 3 + 2 * i
        turn(c, key, n, phrases[i])
        assert "text" not in c.get("/api/requests").json()[0]["questions"][i]
        assert turn(c, key, n, "replay").find("Hangup") is not None
        assert hook(c, key, "turn-" + str(n + 1), CallSid="CA" + "9" * 32, Digits="1").find("Hangup") is not None
        turn(c, key, n + 1, "Yes.")
    res = c.get("/api/requests")
    r = res.json()[0]
    assert r["status"] == "answered" and r["role"] == "Kitchen staff"
    assert r["reference"] == SID[-10:]
    assert all(q["confirmed"] and q["text"] == phrases[i] for i, q in enumerate(r["questions"]))
    assert "no-store" in res.headers["Cache-Control"]
    assert SID not in res.text
    assert client(store).get("/api/requests").json() == []
    assert client(store).post(f"/api/requests/{key}/delete", json={}).status_code == 404
    assert c.post(f"/api/requests/{key}/seen", json={}).is_success
    assert ops.audit(store)["recent"][0]["result_opened"]
    with store.db() as db:
        assert b"test keyword" not in db.execute("SELECT payload FROM requests").fetchone()[0]
    assert c.post(f"/api/requests/{key}/delete", json={}).is_success
    assert not c.get("/api/requests").json()
    assert ops.audit(store)["attempts"] == 1


def test_gaps_and_redaction(live, store):
    c = live
    key = start(c, store)
    turn(c, key, 3, "I am not sure")
    turn(c, key, 4, "Yes")
    turn(c, key, 5, "test only phrase", "0.3")
    turn(c, key, 6, "Call me at 4155550100")
    turn(c, key, 7, "uncorrected")
    turn(c, key, 8, "No")
    hook(c, key, "status", CallStatus="completed")
    r = c.get("/api/requests").json()[0]
    assert r["status"] == "inconclusive" and r["questions"][0]["unclear"]
    assert "reason" in r["questions"][1]
    assert all(word not in str(r["questions"]) for word in ["415555", "uncorrected", "test only phrase"])


@pytest.mark.parametrize(
    ("status", "expect"),
    [("no-answer", "unanswered"), ("busy", "unanswered"), ("failed", "failed"), ("completed", "unanswered")],
)
def test_no_answer(live, store, status, expect):
    key = queue(live)
    calls.reserve(store, NOW)
    hook(live, key, "status", CallStatus=status)
    r = live.get("/api/requests").json()[0]
    assert r["status"] == expect and all("text" not in q for q in r["questions"])


def test_optout(live, store):
    key = start(live, store)
    turn(live, key, 3, "sample")
    turn(live, key, 4, "yes")
    turn(live, key, 5, "Stop calling")
    r = live.get("/api/requests").json()[0]
    assert r["status"] == "declined" and "sample" not in str(r)
    with store.db() as c:
        assert c.execute("SELECT optout FROM restaurants").fetchone()[0] == 1


def test_reservation_rechecks(live, store):
    queue(live)
    with store.db(True) as c:
        c.execute("UPDATE restaurants SET optout=1")
    assert calls.reserve(store, NOW) is None
    assert ops.audit(store)["attempts"] == 0


def test_schedule_and_cleanup(live, store):
    key = queue(live)
    with store.db() as c:
        r = c.execute("SELECT * FROM restaurants").fetchone()
    assert window(r, NOW) == NOW
    assert window(r, NOW - 7200) == NOW - 4500
    with ThreadPoolExecutor(max_workers=5) as pool:
        assert list(pool.map(lambda _: calls.reserve(store, NOW), range(5))).count((key, TO)) == 1
    store.cleanup(NOW + 700)
    assert live.get("/api/requests").json()[0]["status"] == "failed"
    store.cleanup(NOW + TTL)
    assert not live.get("/api/requests").json()
    assert not live.get("/api/bootstrap").json()["places"][0]["available"]


def test_rest_boundary(live, store, monkeypatch):
    key = queue(live)

    def send(url, data, **kw):
        assert url.endswith("/Calls.json")
        assert data["Record"] == "false" and data["To"] == TO
        assert data["Url"] == SITE + "/voice/" + key + "/start"
        return httpx.Response(201, json={"sid": SID}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", send)
    assert calls.dial(store, NOW)
    assert not calls.dial(store, NOW)
    assert live.get("/api/requests").json()[0]["status"] == "ringing"


def test_voluntary_attribution(live, store):
    from studio.runtime import ensure, history, update

    ensure(store, "2026-12-16")
    code = history(store)[0]["code"]
    assert live.post("/api/reel/" + code, json={}).status_code == 404
    assert history(store)[0]["events"] is None
    update(store, code, state="published", published=NOW - 10)
    assert live.post("/api/reel/" + code, json={}).status_code == 404
    update(store, code, permalink="https://www.instagram.com/reel/test-only/")
    assert live.post("/api/reel/" + code, json={}).is_success
    assert live.post("/api/reel/" + code, json={}).is_success
    assert history(store)[0]["events"]["visit"] == 1
    assert history(store)[0]["events"]["delivered"] is None
    r = live.post("/api/review", json={**PICK, "code": code}).json()
    assert history(store)[0]["events"]["offer"] == 1
    assert history(store)[0]["events"]["submitted"] == 0
    body = {**PICK, "token": r["token"], "code": code, "consent": True}
    key = live.post("/api/requests", json=body).json()["id"]
    assert calls.reserve(store, NOW)
    hook(live, key, "start")
    hook(live, key, "turn-1", Digits="1")
    turn(live, key, 2, "kitchen")
    turn(live, key, 3, "test only phrase")
    turn(live, key, 4, "yes")
    hook(live, key, "status", CallStatus="completed")
    for _ in range(2):
        assert live.post("/api/requests/" + key + "/seen", json={}).is_success
    events = history(store)[0]["events"]
    assert all(events[k] == 1 for k in ("review", "submitted", "response", "delivered", "inconclusive"))
    assert events["answered"] == 0
    assert not set(["dish", "allergens", "owner", "request_id"]) & set(events)


def test_queue_reserves_global_capacity(live, store):
    second = list(PLACES)[1]
    with store.db(True) as db:
        db.execute(
            """INSERT INTO restaurants SELECT ?,?,source,?,verified,expires,
            opens,closes,days,optout,dishes FROM restaurants WHERE place=?""",
            (
                second,
                "+14155550103",
                calls.permission_for(store, second, "+14155550103", SITE, "test reference"),
                PLACE,
            ),
        )
    other = client(store)
    second_pick = {**PICK, "place": second}
    offer = other.post("/api/review", json=second_pick).json()
    assert offer["token"]
    second_request = {**second_pick, "token": offer["token"], "consent": True}
    first = queue(live)
    assert not any(v["available"] for v in other.get("/api/bootstrap").json()["places"])
    assert other.post("/api/requests", json=second_request).status_code == 409
    assert live.post(f"/api/requests/{first}/cancel", json={}).is_success
    second_result = other.post("/api/requests", json=second_request).json()
    assert calls.reserve(store, NOW) == (second_result["id"], "+14155550103")
    hook(other, second_result["id"], "status", To="+14155550103", CallStatus="no-answer")
    assert not any(v["available"] for v in live.get("/api/bootstrap").json()["places"])


@pytest.mark.parametrize("limit", ["", "0", "-1", "NaN", "1.2", "999999999999"])
def test_invalid_call_budgets_fail_closed(live, monkeypatch, limit):
    monkeypatch.setenv("CALL_LIMIT", limit)
    assert not calls.enabled()
    assert live.post("/api/review", json=PICK).json()["token"] is None


def test_new_staff_requires_fresh_consent(live, store):
    key = start(live, store)
    handoff = turn(live, key, 3, "One second, let me get the chef")
    assert handoff.find("Pause") is not None
    assert "automated" in handoff.findall("Say")[-1].text
    assert handoff.find("Gather").get("input") == "dtmf"
    row = live.get("/api/requests").json()[0]
    assert "role" not in row and "consent" not in row
    # Saying yes cannot stand in for the keypad on the permission step.
    assert turn(live, key, 4, "yes").find("Hangup") is not None
    assert live.get("/api/requests").json()[0]["status"] == "unanswered"


def test_resumed_handoff_never_mix_roles(live, store):
    key = begin(live, store)
    hook(live, key, "turn-1", Digits="1")
    turn(live, key, 2, "please hold")
    hook(live, key, "turn-3", Digits="1")
    turn(live, key, 4, "cook")
    turn(live, key, 5, "test only phrase")
    turn(live, key, 6, "yes")
    turn(live, key, 7, "let me transfer you")
    row = live.get("/api/requests").json()[0]
    assert row["role"] == "Cook"
    assert row["status"] == "inconclusive"
    assert row["questions"][0]["confirmed"]
    assert "text" not in row["questions"][1]


def test_generic_assurances_and_contacts():
    for answer in (
        "no",
        "all good",
        "as far as I know",
        "I guess",
        "guaranteed",
        "It is safe",
        "could have changed",
    ):
        assert calls.uncertain(answer)
    for private in ("text me at", "five five five oh one oh zero", "My name is", "example@example.invalid"):
        assert not calls.usable(private, 0.97)


def test_cross_contact_and_generic_reassurances():
    for term in ("cross-contact", "CROSS CONTACT", "cross‑contact", "crosscontact"):
        assert calls.usable(f"test keyword {term}", 0.95)
        assert not calls.usable(f"{term}, please contact me", 0.95)
    for private in ("contact our team", "contact number", "cross contact details"):
        assert not calls.usable(private, 0.95)
    for phrase in ("Yes we can.", "we can try", "there's no chance", "100% certain", "we’ll do our best"):
        assert calls.clarification(dict(text=phrase, topic="accommodations"), ["Peanuts"])


def test_provider_status_and_price_are_separate(live, store, monkeypatch):
    key = start(live, store)
    turn(live, key, 3, "test only phrase")
    turn(live, key, 4, "yes")
    hook(live, key, "status", CallStatus="completed")
    live.post(f"/api/requests/{key}/seen", json={})
    body = {
        "sid": SID,
        "account_sid": os.environ["TWILIO_ACCOUNT_SID"],
        "to": TO,
        "from": FROM,
        "status": "completed",
        "duration": "60",
        "price": None,
        "price_unit": "USD",
    }

    def get(url, auth, **kwargs):
        assert url.endswith("/" + SID + ".json") and auth == calls.auth()
        return httpx.Response(200, json=body, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", get)
    assert ops.audit(store)["provider_checked_replies_opened"] == 0
    ops.reconcile(store, now=NOW + 90)
    a = ops.audit(store)
    assert a["unpriced_attempts"] == 1 and a["provider_checked_replies_opened"] == 1
    assert a["recent"][0]["seconds"] == 60 and a["recent"][0]["voice_cost"] is None
    assert SID not in str(a) and TO not in str(a) and "test only phrase" not in str(a)
    body["to"] = FROM
    with pytest.raises(ValueError, match="identity"):
        ops.reconcile(store, now=NOW + 90)
    body.update(to=TO, price="-0.0100")
    ops.reconcile(store, now=NOW + 90)
    assert ops.audit(store)["voice_charges"] == [{"currency": "USD", "cost": 0.01, "n": 1, "priced": 1}]


def test_timeout_removes_unconfirmed_wording(live, store):
    key = start(live, store)
    turn(live, key, 3, "test only phrase")
    turn(live, key, 4, "yes")
    turn(live, key, 5, "private test input")
    store.cleanup(NOW + 720)
    with store.db() as db:
        r = db.execute("SELECT * FROM requests").fetchone()
        assert r["status"] == "inconclusive"
        assert "private test input" not in str(store.unpack(r))
        assert store.unpack(r)["questions"][0]["confirmed"]


def test_partial_ingredient_answer_is_flagged(live, store):
    key = start(live, store)
    for n, phrase in enumerate(["test keyword peanuts", "test keyword substitute", "test keyword surfaces"]):
        turn(live, key, 3 + 2 * n, phrase)
        turn(live, key, 4 + 2 * n, "yes")
    result = live.get("/api/requests").json()[0]
    assert result["status"] == "inconclusive"
    first = result["questions"][0]
    assert first["confirmed"] and first["unclear"] and "every allergy" in first["reason"]
    assert not result["questions"][1]["unclear"]


def test_cookie_authentication(store):
    c = client(store)
    name = app.cookie_name()
    signed = c.cookies.get(name)
    assert len(signed.split(".")) == 2
    c.cookies.clear()
    c.cookies.set(name, store.id() + "." + signed.split(".")[-1])
    assert c.get("/api/requests").status_code == 401
    c.cookies.clear()
    c.get("/api/bootstrap")
    assert c.cookies.get(name) != signed


def test_unspecified_role_and_generic_response():
    assert "unclear" in calls.role("My manager said so")
    assert "unclear" in calls.role("I can get the chef")
    assert calls.role("Kitchen staff") == "Kitchen staff"
    for topic in PICK["topics"] + ["fryer", "labels"]:
        assert calls.clarification({"topic": topic, "text": "Sounds good to me"}, PICK["allergens"])


def test_ingredient_labels_are_separate_and_bounded(live):
    selection = {**PICK, "topics": ["ingredients", "labels", "cross_contact", "fryer"]}
    review = live.post("/api/review", json=selection).json()
    assert review["token"] and len(review["questions"]) == 4
    assert "four questions" in review["opening"]
    question = review["questions"][-1]
    assert question["topic"] == "labels" and all(
        v in question["question"] for v in ("Test tacos", "peanuts", "tree nuts", "warnings")
    )
    assert (
        live.post(
            "/api/review", json={**selection, "topics": selection["topics"] + ["accommodations"]}
        ).status_code
        == 422
    )
    assert calls.clarification({**question, "text": "test keywords peanuts tree nuts"}, PICK["allergens"])
    assert calls.clarification({**question, "text": "test keyword label peanuts"}, PICK["allergens"])
    assert not calls.clarification(
        {**question, "text": "test keywords label peanuts tree nuts"}, PICK["allergens"]
    )
    assert calls.clarification({**question, "text": "test label may contain peanuts tree nuts"}, PICK["allergens"])


def test_until_conversation_finishes_no_answer_or_role_escapes(live, store):
    key = start(live, store)
    turn(live, key, 3, "fixture about peanuts and tree nuts")
    turn(live, key, 4, "Yes, that's right.")
    waiting = live.get("/api/requests").json()[0]
    assert waiting["status"] == "talking"
    assert "role" not in waiting and "consent" not in waiting
    assert all(not q.get("text") and not q.get("confirmed") for q in waiting["questions"])
    with store.db() as db:
        assert store.unpack(db.execute("SELECT * FROM requests").fetchone())["questions"][0]["confirmed"]
    turn(live, key, 5, "I withdraw consent")
    receipt = live.get("/api/requests").json()[0]
    assert receipt["status"] == "declined"
    with store.db() as db:
        assert "fixture" not in str(store.unpack(db.execute("SELECT * FROM requests").fetchone()))
    assert "fixture" not in str(receipt)


def test_staff_can_ask_for_repeat_correct_and_skip(live, store):
    key = start(live, store)
    repeat = turn(live, key, 3, "Pardon?")
    assert "Of course" in repeat.find("Gather/Say").text and "Test tacos" in repeat.find("Gather/Say").text
    turn(live, key, 4, "first fixture to discard")
    result = turn(live, key, 5, "Can you repeat that?")
    assert "first fixture" in result.find("Say").text
    assert "Test tacos" in turn(live, key, 6, "Yes, except the first part.").find("Gather/Say").text
    turn(live, key, 7, "corrected fixture keywords peanuts and tree nuts")
    turn(live, key, 8, "Yeah, that’s correct.")
    turn(live, key, 9, "Can we skip that one?")
    turn(live, key, 10, "Skip")
    receipt = live.get("/api/requests").json()[0]
    assert receipt["status"] == "inconclusive" and "discard" not in str(receipt)
    assert receipt["questions"][0]["text"].startswith("corrected")
    assert all("skipped" in q["reason"] for q in receipt["questions"][1:])


def test_wrong_number_blocks_new_attempts(live, store):
    key = start(live, store)
    turn(live, key, 3, "You have the wrong restaurant")
    assert live.get("/api/requests").json()[0]["status"] == "declined"
    with store.db() as db:
        assert db.execute("SELECT optout FROM restaurants WHERE place=?", (PLACE,)).fetchone()[0] == 1


def test_no_qualifiers_in_confirmation_or_assumptions_about_role():
    for s in ("Yes but", "Yeah not exactly", "Correct except", "Right, unless", "No", "right? no.", "Yes. Maybe."):
        assert not calls.agreed(s, 0.95)
    for s in ("Yeah, correct.", "yes, that's correct", "Exactly!", "That's right.", "Yes."):
        assert calls.agreed(s, 0.91)
        assert not calls.agreed(s, 0.3)
    assert calls.role("I'm the kitchen manager") == "Manager"
    for s in ("I don't manage this kitchen", "I used to manage", "I'm not the chef", "I'm looking for the chef"):
        assert "unclear" in calls.role(s)
    for personal in ("I am Testname", "ask for Testname", "here at gmail dot com"):
        assert not calls.usable(personal, 0.95)
    for s in (
        "no risk of tree nuts or peanuts",
        "We can handle that",
        "Our kitchen is allergen free",
        "hard to say",
        "no worries",
    ):
        assert calls.uncertain(s)


def test_context_answers_use_only_the_approved_scope():
    data = dict(PICK, consent=NOW, number=TO, owner="private_test")
    for s in ("What's the allergy?", "Which dish?", "What are they allergic to again?"):
        context = calls.context_request(s, data)
        assert "peanuts or tree nuts" in context and "Test tacos" in context
        assert TO not in context and "private_test" not in context
        assert "whole kitchen" in calls.context_request(s, dict(data, dish=""))
    for s in ("How severe is it?", "Can they have traces?", "How bad is their allergy?"):
        assert "can’t speak to severity" in calls.context_request(s, data)
    for s in ("Can I get a name?", "What's their reservation?", "What time are they coming?"):
        assert "personal details" in calls.context_request(s, data)
    assert "automated assistant" in calls.context_request("Are you a person?", data)
    assert "preparation" in calls.context_request("What's cross contact?", data)
    assert calls.context_request("test keyword cross-contact", data) is None


def test_questions_from_staff_are_never_quoted_as_answers(live, store):
    key = start(live, store)
    asked = turn(live, key, 3, "How severe is it?")
    assert "severity" in asked.find("Gather/Say").text
    assert "Test tacos" in asked.find("Gather/Say").text
    turn(live, key, 4, "fixture peanuts tree nuts")
    confirmation = turn(live, key, 5, "Who is this?")
    assert "automated assistant" in confirmation.find("Say").text
    assert "fixture peanuts tree nuts" in confirmation.find("Say").text
    assert "yes or no" in confirmation.find("Gather/Say").text
    turn(live, key, 6, "Yes")
    assert turn(live, key, 7, "What is their name?").find("Hangup") is not None
    row = live.get("/api/requests").json()[0]
    assert row["status"] == "inconclusive"
    assert row["questions"][0]["text"] == "fixture peanuts tree nuts"
    assert all("text" not in q for q in row["questions"][1:])
    assert all(x not in str(row) for x in ("severity", "Who is this", "their name"))


def test_pause_and_lookup_require_new_speech_consent(live, store):
    key = start(live, store)
    ask = turn(live, key, 3, "Let me check that for you")
    assert ask.find("Gather").get("input") == "dtmf"
    assert ask.find("Pause") is not None
    turn(live, key, 4, "fixture after no keypad consent")
    row = live.get("/api/requests").json()[0]
    assert row["status"] == "unanswered" and "fixture" not in str(row)


def test_automatic_read_only_matching_and_no_resurrection(live, store, monkeypatch):
    key = start(live, store)
    turn(live, key, 3, "fixture keywords peanuts and tree nuts")
    turn(live, key, 4, "yes")
    hook(live, key, "status", CallStatus="completed")
    record = dict(
        sid=SID,
        account_sid=os.environ["TWILIO_ACCOUNT_SID"],
        to=TO,
        **{"from": FROM},
        status="completed",
        duration="62",
        price=None,
        price_unit="USD",
    )
    read = []

    def get(url, **kw):
        read.append(url)
        return httpx.Response(200, json=record)

    monkeypatch.setattr(httpx, "get", get)
    assert ops.reconcile(store, automatic=True, now=NOW + 29) == 0
    assert ops.reconcile(store, automatic=True, now=NOW + 33) == 1
    assert ops.reconcile(store, automatic=True, now=NOW + 40) == 0
    assert len(read) == 1
    result = live.get("/api/requests").json()[0]
    assert result["provider_checked"] == NOW + 33 and result["provider_seconds"] == 62
    assert ops.audit(store)["unpriced_attempts"] == 1

    def delete_in_flight(url, **kwargs):
        assert live.post("/api/requests/" + key + "/delete", json={}).is_success
        return httpx.Response(200, json=dict(record, price="-0.5"))

    monkeypatch.setattr(httpx, "get", delete_in_flight)
    assert ops.reconcile(store, automatic=True, now=NOW + 95) == 1
    assert ops.reconcile(store, automatic=True, now=NOW + 999) == 0
    assert ops.audit(store)["unpriced_attempts"] == 1
    assert not live.get("/api/requests").json()


def test_contradictory_record_blocks_display_and_is_not_auto_retried(live, store, monkeypatch):
    key = start(live, store)
    turn(live, key, 3, "fixture keywords peanuts and tree nuts")
    turn(live, key, 4, "yes")
    hook(live, key, "status", CallStatus="completed")
    record = dict(
        sid=SID,
        account_sid=os.environ["TWILIO_ACCOUNT_SID"],
        to=TO,
        **{"from": FROM},
        status="no-answer",
        duration="0",
        price="0",
        price_unit="USD",
    )
    monkeypatch.setattr(httpx, "get", lambda *a, **k: httpx.Response(200, json=record))
    with pytest.raises(ValueError, match="status mismatch"):
        ops.reconcile(store, automatic=True, now=NOW + 60)
    assert ops.reconcile(store, automatic=True, now=NOW + 720) == 0
    result = live.get("/api/requests").json()[0]
    assert result["provider_disputed"] and result["status"] == "failed" and "fixture" not in str(result)
    assert not result.get("provider_checked")
    assert ops.audit(store)["provider_checked_replies_opened"] == 0
    assert ops.audit(store)["recent"][0]["provider_disputed"]


@pytest.mark.parametrize("order", ["opened-first", "matched-first"])
def test_proof_credit_orders_and_voluntary_feedback(live, store, monkeypatch, order):
    from studio.runtime import ensure, history, update

    ensure(store, "2026-12-16")
    code = history(store)[0]["code"]
    update(
        store, code, state="published", published=NOW - 10, permalink="https://www.instagram.com/reel/test-only/"
    )
    assert live.post("/api/reel/" + code, json={}).is_success
    choice = {**PICK, "code": code}
    token = live.post("/api/review", json=choice).json()["token"]
    key = live.post("/api/requests", json=dict(choice, consent=True, token=token)).json()["id"]
    assert calls.reserve(store, NOW)
    hook(live, key, "start")
    hook(live, key, "turn-1", Digits="1")
    turn(live, key, 2, "kitchen")
    for i, keyword in enumerate(("peanuts and tree nuts", "substitute", "utensils")):
        turn(live, key, 3 + i * 2, "fixture keyword " + keyword)
        turn(live, key, 4 + i * 2, "Yes")
    url = "/api/requests/" + key + "/"
    assert live.post(url + "helped", json={}).status_code == 409
    record = dict(
        sid=SID,
        account_sid=os.environ["TWILIO_ACCOUNT_SID"],
        to=TO,
        **{"from": FROM},
        status="completed",
        duration="60",
        price=None,
        price_unit="USD",
    )
    monkeypatch.setattr(httpx, "get", lambda *a, **k: httpx.Response(200, json=record))
    if order == "matched-first":
        ops.reconcile(store, now=NOW + 45)
    for _ in range(2):
        assert live.post(url + "seen", json={}).is_success
    if order == "opened-first":
        assert history(store)[0]["events"]["matched_opened"] is None
    assert history(store)[0]["events"]["helped"] == 0
    for _ in range(2):
        assert live.post(url + "helped", json={}).is_success
        ops.reconcile(store, now=NOW + 55)
    assert live.post(url + "missing", json={}).status_code == 409
    events = history(store)[0]["events"]
    assert events["matched_opened"] == events["matched_complete"] == events["helped"] == 1
    assert ops.audit(store)["optional_feedback_on_visible_receipts"] == {"helped": 1, "missing": 0}
    record["to"] = FROM
    with pytest.raises(ValueError, match="identity"):
        ops.reconcile(store, now=NOW + 60)
    assert history(store)[0]["events"]["matched_complete"] is None
    assert history(store)[0]["log_conflict"]
    assert ops.audit(store)["optional_feedback_on_visible_receipts"] is None
    assert live.post(url + "delete", json={}).is_success
    assert history(store)[0]["events"]["helped"] == 1


def test_introduction_is_bound_to_the_diners_approval(live, store, monkeypatch):
    review = live.post("/api/review", json=PICK).json()
    assert "three questions" in review["opening"]
    assert all(x not in review["opening"] for x in ("|", "peanuts", "Test tacos"))
    script = calls.introduction
    monkeypatch.setattr(calls, "introduction", lambda *args: "changed" + script(*args))
    assert live.post("/api/requests", json={**PICK, "consent": True, "token": review["token"]}).status_code == 409
    monkeypatch.setattr(calls, "introduction", script)
    key = queue(live)
    assert calls.reserve(store, NOW)
    intro = hook(live, key, "start")
    assert intro.find("Say").text + intro.find("Gather/Say").text == review["opening"]


@pytest.mark.parametrize("field", ["record", "dba", "street", "name"])
def test_identity_change_pauses_calls_and_keeps_receipt(live, store, monkeypatch, field):
    queue(live)
    before = calls.location(PLACE)
    monkeypatch.setitem(PLACES, PLACE, {**PLACES[PLACE], field: "DIFFERENT"})
    assert not calls.reserve(store, NOW)
    assert not any(q["available"] for q in live.get("/api/bootstrap").json()["places"])
    assert live.post("/api/review", json=PICK).json()["token"] is None
    receipt = live.get("/api/requests").json()[0]
    assert receipt["status"] == "failed" and receipt["location"] == before
    assert not ops.audit(store)["attempts"]


def test_withdrawal_during_call_suppresses_all_unshared_wording(live, store):
    key = start(live, store)
    turn(live, key, 3, "test keywords peanuts and tree nuts")
    turn(live, key, 4, "yes")
    ops.pause(store, PLACE)
    row = live.get("/api/requests").json()[0]
    assert row["status"] == "declined" and "role" not in row
    assert turn(live, key, 5, "new test").find("Hangup") is not None
    with store.db() as c:
        data = store.unpack(c.execute("SELECT * FROM requests").fetchone())
        assert all("text" not in q and "confirmed" not in q for q in data["questions"])
        assert "role" not in data and "consent" not in data


def test_withdrawal_wipes_content_and_reverses_verified_credit(live, store):
    from studio.learning import insights
    from studio.runtime import ensure, history, update
    from tablecall import records

    ensure(store, "2026-12-16")
    code = history(store)[0]["code"]
    update(
        store, code, state="published", permalink="https://www.instagram.com/reel/test-only/", published=NOW - 10
    )
    assert live.post("/api/reel/" + code, json={}).is_success
    selection = dict(PICK, code=code)
    token = live.post("/api/review", json=selection).json()["token"]
    key = live.post("/api/requests", json=dict(selection, consent=True, token=token)).json()["id"]
    topic = f"/api/requests/{key}/"
    assert calls.reserve(store, NOW)
    hook(live, key, "start")
    hook(live, key, "turn-1", Digits="1")
    turn(live, key, 2, "kitchen")
    with pytest.raises(ValueError):
        ops.withdraw_reply(store, PLACE, SID, NOW + 30)
    for i, keyword in enumerate(("peanuts and tree nuts", "substitute", "utensils")):
        turn(live, key, 3 + 2 * i, "fixture keyword " + keyword)
        turn(live, key, 4 + 2 * i, "yes")
    r = live.get("/api/requests").json()[0]
    assert r["status"] == "answered"
    assert live.post(topic + "acknowledge-withdrawal", json={}).status_code == 409
    assert live.post(topic + "seen", json={}).is_success
    assert live.post(topic + "helped", json={}).is_success
    log = ("completed", 90, "0.99", "USD")
    records.save(store, key, SID, NOW + 120, log)
    assert history(store)[0]["events"]["matched_opened"] == 1
    assert ops.audit(store)["provider_checked_replies_opened"] == 1
    for pid, sid, time in [
        (PLACE, SID[-10:], NOW + 130),
        (PLACE, "CA" + "a" * 32, NOW + 130),
        ("different", SID, NOW + 130),
        (PLACE, SID, NOW + TTL),
    ]:
        with pytest.raises(ValueError):
            ops.withdraw_reply(store, pid, sid, time)
    ops.withdraw_reply(store, PLACE, SID, NOW + 150)
    ops.withdraw_reply(store, PLACE, SID, NOW + 153)
    assert live.post(topic + "seen", json={}).status_code == 409
    assert live.post(topic + "helped", json={}).status_code == 409
    # Late provider checks must neither disclose nor re-credit discarded wording.
    records.save(store, key, SID, NOW + 180, log)
    r = live.get("/api/requests").json()[0]
    assert r["status"] == "withdrawn" and r["withdrawn_at"] == NOW + 150 and not r["seen"]
    assert "role" not in r and "feedback" not in r
    assert all(set(q) == {"question", "topic"} for q in r["questions"])
    with store.db() as c:
        payload = store.unpack(c.execute("SELECT * FROM requests WHERE id=?", (key,)).fetchone())
        assert "fixture keyword" not in json.dumps(payload)
        assert payload["was_opened"]
    assert ops.audit(store)["provider_checked_replies_opened"] == 0
    events = history(store)[0]["events"]
    # The stored credit is reversed. This leaves a historical display without a
    # valid matched reply, so the comparison rates become unavailable.
    with store.db() as c:
        credits = dict(c.execute("SELECT kind,sum(n) FROM events WHERE code=? GROUP BY kind", (code,)))
        assert credits["matched_opened"] == credits["matched_complete"] == 0
    assert events["matched_opened"] is events["matched_complete"] is None and events["withdrawn"] == 1
    record = insights(history(store), NOW + 185)["reels"][0]
    assert record["withdrawn_reply"] is True
    assert record["opt_in"]["delivered"] is None and record["helpful_share_of_ratings"] is None
    assert live.post(topic + "acknowledge-withdrawal", json={}).is_success
    assert live.get("/api/requests").json()[0]["seen"]
    assert live.post(topic + "delete", json={}).is_success
    with pytest.raises(ValueError):
        ops.withdraw_reply(store, PLACE, SID, NOW + 210)
