"""Browser-to-ASGI integration. No phone network, accounts, real staff replies or private data."""

import os
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from tablecall import calls, ops
from tablecall.store import PLACES
from tests.test_calls import NOW, PLACE, SID, SITE, hook, turn
from tests.test_calls import live as live


@pytest.mark.parametrize("example", ["unanswered", "inconclusive", "feedback", "withdrawn"])
def test_end_to_end_browser(live, store, example, monkeypatch):
    monkeypatch.setitem(PLACES, PLACE, dict(PLACES[PLACE], name="Test kitchen", street="Test location"))
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
        p = b.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
        p.set_default_timeout(8000)
        faults = []
        p.on("pageerror", lambda e: faults.append(str(e)))

        def route(handler):
            request = handler.request
            if not request.url.startswith(SITE + "/"):
                faults.append("unexpected origin")
                handler.abort()
                return
            headers = {
                k: v
                for k, v in request.headers.items()
                if k in {"content-type", "origin", "x-tablecall", "sec-fetch-site"}
            }
            response = live.request(request.method, request.url, content=request.post_data_buffer, headers=headers)
            handler.fulfill(status=response.status_code, headers=dict(response.headers), body=response.content)

        p.route("**/*", route)
        p.goto(SITE, wait_until="networkidle")
        p.get_by_role("button", name="Taking calls (1)").click()
        assert p.locator(".restaurant").count() == 1
        p.get_by_role("button", name="Test kitchen", exact=False).first.click()
        p.get_by_text("Peanuts", exact=True).click()
        p.get_by_text("Dish or ingredient", exact=True).click()
        p.get_by_role("button", name="Test tacos", exact=True).click()
        p.get_by_text("Review questions").click()
        p.get_by_text("How the call starts", exact=True).click()
        assert "automated assistant" in p.locator(".record.opening").inner_text()
        submit = p.get_by_role("button", name="Request one call")
        assert submit.is_disabled()
        p.locator("label.agree input").check()
        submit.click()
        p.get_by_text("Call scheduled", exact=True).wait_for()
        p.locator(".callable").wait_for(state="detached")
        assert p.locator(".restaurant").count() > 1
        key = live.get("/api/requests").json()[0]["id"]
        calls.reserve(store, NOW)
        if example == "unanswered":
            hook(live, key, "status", CallStatus="no-answer")
        elif example in ("feedback", "withdrawn"):
            hook(live, key, "start")
            hook(live, key, "turn-1", Digits="1")
            turn(live, key, 2, "test", "0.2")
            turn(live, key, 3, "TEST_ONLY_PLACEHOLDER")
            turn(live, key, 4, "yes")
            hook(live, key, "status", CallStatus="completed")
        else:
            hook(live, key, "start")
            hook(live, key, "turn-1", Digits="1")
            turn(live, key, 2, "test", "0.2")
            turn(live, key, 3, "", "0")
            turn(live, key, 4, "", "0")
        p.get_by_text("No answer" if example == "unanswered" else "More to confirm", exact=True).wait_for()
        assert p.locator(".question").count() == 3
        if example == "withdrawn":
            assert p.locator("blockquote").count() == 1
            p.evaluate("window.dispatchEvent(new Event('offline'))")
            p.get_by_role("button", name="Check for updates").wait_for()
            assert not p.locator("blockquote").count()
            ops.withdraw_reply(store, PLACE, SID, NOW + 75)
            p.get_by_role("button", name="Check for updates").click()
            p.get_by_text("Reply withdrawn", exact=True).wait_for()
            assert "TEST_ONLY_PLACEHOLDER" not in p.locator("dialog").inner_text()
            assert not p.locator(".feedback").count()
            assert not live.get("/api/requests").json()[0]["seen"]
            p.get_by_role("button", name="I’ve seen this update").click()
            p.get_by_role("button", name="I’ve seen this update").wait_for(state="detached")
            assert live.get("/api/requests").json()[0]["seen"]
        elif example == "feedback":
            assert p.locator("blockquote").count() == 1
            p.get_by_role("button", name="Still missing details").click()
            p.get_by_text("Thanks for letting us know you still had questions.").wait_for()
            assert live.get("/api/requests").json()[0]["feedback"] == "missing"
        else:
            assert not p.locator("blockquote").count() and not p.locator(".feedback").count()
        assert p.locator(".caution").count() == 3
        assert not faults, faults
        if example != "feedback" and (folder := os.getenv("EXAMPLE_DIR")):
            # Explain fixture provenance outside the app; never present this as a live call.
            path = Path(folder)
            path.mkdir(exist_ok=True, parents=True)
            p.evaluate("""() => {
                const sheet=document.querySelector(".sheet")
                const fixture=document.createElement("div")
                fixture.setAttribute("style","background:#102d64;color:white;letter-spacing:1px;font-weight:800;font-size:12px;text-align:center;padding:13px;margin:12px 0")
                fixture.textContent="UI TEST ONLY  /  NO CALL PLACED"
                sheet.prepend(fixture)
                document.querySelector("dialog").style.maxHeight="none"
                document.querySelector(".tool").style.display="none"
            }""")
            h = p.locator(".sheet").evaluate("e=>e.scrollHeight")
            p.set_viewport_size({"width": 390, "height": h + 22})
            p.locator(".sheet").screenshot(path=path / (example + ".png"))
        p.get_by_text("Delete request", exact=True).click()
        p.get_by_text("Permanently delete request").click()
        p.get_by_text("No requests yet").wait_for()
        assert live.get("/api/requests").json() == []
        b.close()
