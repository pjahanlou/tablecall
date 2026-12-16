"""Approved examples, never restaurant claims. Synthetic provider data remains on an isolated test volume."""

import json
import os

import pytest
from playwright.sync_api import sync_playwright
from pydantic import ValidationError

from ops.guide import data
from studio.runtime import ensure, history, update
from tablecall import calls
from tablecall.followups import EXAMPLES, published_example
from tablecall.questions import Selection, questions
from tests.test_calls import NOW, PLACE, SITE, TO, hook, turn
from tests.test_calls import live as live

PICK = dict(
    place=PLACE,
    dish="Tacos",
    scope="dish",
    allergens=["Peanuts", "Tree nuts"],
    topics=["ingredients", "followup-salsa-0-0", "followup-salsa-0-1", "cross_contact"],
)


def test_off_topic_is_still_unresolved():
    q = EXAMPLES[2]["questions"][0]
    assert calls.clarification({**q, "text": "The wait is ten minutes."}, ["Peanuts"])
    assert calls.clarification({**q, "text": "Maybe the salsa does."}, ["Peanuts"])
    assert calls.clarification({**q, "text": "Yes it is absolutely safe."}, ["Peanuts"])
    assert calls.clarification({**q, "text": "Fixture about salsa ingredients."}, ["Peanuts"]) is None


def test_all_examples_match_and_dish_and_allergies_are_bound():
    examples = data()["examples"]
    assert len(examples) == 108
    assert len({q["question"] for e in examples for q in e["questions"]}) == 216
    for e in examples:
        for variant in e["names"]:
            options = dict(
                PICK,
                dish=variant.upper(),
                allergens=[e["allergy"]],
                topics=["ingredients"] + [q["topic"] for q in e["questions"]],
            )
            generated = questions(Selection(**options))
            assert generated[0]["topic"] == "ingredients" and generated[1:] == e["questions"]
            assert e["allergy"].lower() in generated[0]["question"]
            for extra in (
                {"scope": "kitchen", "dish": ""},
                {"dish": "another dish"},
                {"allergens": ["Lentils"]},
                {"topics": options["topics"][1:]},
                {"topics": ["ingredients", "followup-not-a-prompt"]},
                {"topics": options["topics"] + ["labels", "fryer"]},
            ):
                with pytest.raises(ValidationError):
                    Selection(**dict(options, **extra))


def test_call_preview_and_spoken_order_are_identical(live, store):
    # An example name never substitutes for a menu term approved by a partner.
    assert live.post("/api/review", json=PICK).json()["token"] is None
    with store.db(True) as c:
        c.execute("UPDATE restaurants SET dishes=? WHERE place=?", (json.dumps(["Tacos"]), PLACE))
    offer = live.post("/api/review", json=PICK).json()
    assert offer["token"] and "four questions" in offer["opening"]
    body = dict(PICK, token=offer["token"], consent=True)
    assert live.post("/api/requests", json=dict(body, topics=PICK["topics"][:-1])).status_code == 409
    key = live.post("/api/requests", json=body).json()["id"]
    assert calls.reserve(store, NOW) == (key, TO)
    hook(live, key, "start")
    hook(live, key, "turn-1", Digits="1")
    response = turn(live, key, 2, "test role")
    for i, item in enumerate(offer["questions"]):
        assert item["question"] in "".join(response.itertext())
        response = turn(live, key, 3 + i, "skip")
    assert response.find("Hangup") is not None
    receipt = live.get("/api/requests").json()[0]
    assert receipt["status"] == "inconclusive" and not any(q.get("text") for q in receipt["questions"])


def test_reel_is_a_suggestion_only(live, store):
    ensure(store, "2026-12-16")
    r = history(store)[0]
    code = r["code"]
    assert live.post("/api/reel/" + code, json={}).status_code == 404
    update(
        store, code, state="published", published=NOW - 10, permalink="https://www.instagram.com/reel/test-only/"
    )
    assert published_example({"story": dict(r["plan"]["story"], questions=["arbitrary text"])}) is None
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
        page = browser.new_page(viewport={"width": 360, "height": 798}, reduced_motion="reduce")
        page.set_default_timeout(6000)
        failures = []
        page.on("pageerror", lambda err: failures.append(str(err)))

        def forward(handler):
            req = handler.request
            if not req.url.startswith(SITE + "/"):
                failures.append("External request")
                handler.abort()
                return
            headers = {
                k: v
                for k, v in req.headers.items()
                if k in {"content-type", "origin", "x-tablecall", "sec-fetch-site"}
            }
            res = live.request(req.method, req.url, content=req.post_data_buffer, headers=headers)
            handler.fulfill(status=res.status_code, headers=dict(res.headers), body=res.content)

        page.route("**/*", forward)
        page.goto(SITE + "/ig", wait_until="networkidle")
        assert history(store)[0]["events"]["visit"] == 0
        page.locator("fieldset.recent button").first.click()
        page.get_by_role("button", name="Use code").click()
        page.locator(".restaurant").first.click()
        assert not page.locator(".chips [aria-pressed=true]").count()
        assert not page.locator("#dish").count()
        page.get_by_role("button", name="Try these questions").click()
        assert page.locator("#dish").input_value() == EXAMPLES[0]["food"].lower()
        assert page.locator(".followups input:checked").count() == 2
        page.get_by_text("Review questions", exact=True).click()
        page.get_by_text("Show questions to staff").click()
        assert page.locator(".staffcard li").all_inner_texts()[1:3] == r["plan"]["story"]["questions"]
        assert history(store)[0]["events"]["visit"] == 1
        assert history(store)[0]["events"]["offer"] == 0
        assert history(store)[0]["events"]["submitted"] is None
        assert not failures
        browser.close()
