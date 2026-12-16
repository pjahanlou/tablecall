"""Reserved numbers, isolated storage and an in-memory server. These tests send no invitations."""

import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from playwright.sync_api import sync_playwright

from tablecall import app, calls, ops, partners
from tablecall.store import PLACES, TTL
from tests.test_calls import FROM, NOW, PLACE, SITE, TO, client, queue

OPTIONS = ["2026-12-15T15:00", "2026-12-16T14:00"]
FIRST = NOW + 45 * 60
REF = "operator verified fixture"
BASE = dict(place=PLACE, number=TO, source=SITE, dishes=["Test tacos"], slots=OPTIONS)


@pytest.fixture
def pilot(store, monkeypatch):
    monkeypatch.setattr(app, "current", lambda: NOW)
    monkeypatch.setattr(partners, "time", SimpleNamespace(time=lambda: NOW))
    monkeypatch.setattr(partners, "valid_phone", lambda n: n == TO)
    monkeypatch.setitem(PLACES, PLACE, dict(PLACES[PLACE], name="Test kitchen", street="Test location"))
    for key, val in dict(
        PUBLIC_ORIGIN=SITE,
        TWILIO_ACCOUNT_SID="AC" + "2" * 32,
        TWILIO_AUTH_TOKEN="test-only",
        TWILIO_FROM=FROM,
        CALLS_ENABLED="yes",
        CALL_LIMIT="1",
    ).items():
        monkeypatch.setenv(key, val)
    return partners.invite(store, **BASE)


def test_invitation_cannot_self_activate(store, pilot):
    c = client(store)
    key = pilot["link"].split("#")[1]
    assert key not in str(partners.invitation_status(store))
    assert not ops.audit(store)["eligible_partners"]
    assert not c.get("/api/bootstrap").json()["places"][0]["available"]
    assert c.post("/api/partner", json=dict(token=store.id(), action="read")).status_code == 409
    req = dict(token=key, action="accept", agree=True, slot=FIRST)
    with pytest.raises(ValueError):
        partners.activate(store, pilot["id"], REF)
    for bad in ({"number": FROM}, {"slot": "2026-12-15T11:00"}, {"agree": 1}, {"place": PLACE}):
        assert c.post("/api/partner", json=req | bad).status_code == 422
    for bad in ({"slot": FIRST + 1}, {"agree": False}):
        assert c.post("/api/partner", json=req | bad).status_code == 409
    assert c.post("/api/partner", json=req).json()["state"] == "accepted"
    assert c.post("/api/partner", json=req).status_code == 409
    with pytest.raises(ValueError):
        partners.invite(store, **BASE)
    assert not c.get("/api/bootstrap").json()["places"][0]["available"]
    assert ops.audit(store)["attempts"] == 0
    partners.activate(store, pilot["id"], REF)
    with pytest.raises(ValueError):
        partners.activate(store, pilot["id"], REF)
    active = c.get("/api/bootstrap").json()["places"][0]
    assert active["available"] == FIRST
    assert active["dishes"] == ["Test tacos"]
    key2 = queue(c)
    assert calls.reserve(store, NOW) is None
    assert calls.reserve(store, FIRST) == (key2, TO)
    assert not calls.reserve(store, FIRST + 1)
    with store.db() as db:
        saved = db.execute("SELECT * FROM invitations").fetchone()
        assert key not in str(dict(saved)) and TO not in str(dict(saved))
        assert partners.TERMS in store.unpack(saved)["terms"]


def test_withdrawal_blocks_queued_and_later_contact(store, pilot):
    token = pilot["link"].split("#")[1]
    c = client(store)
    assert c.post("/api/partner", json=dict(token=token, action="accept", agree=True, slot=FIRST)).is_success
    partners.activate(store, pilot["id"], REF)
    queue(c)
    assert c.post("/api/partner", json=dict(token=token, action="withdraw")).json()["state"] == "withdrawn"
    assert c.get("/api/requests").json()[0]["status"] == "cancelled"
    assert not calls.reserve(store, FIRST) and not ops.audit(store)["attempts"]
    with pytest.raises(ValueError, match="opt-out"):
        partners.invite(store, **BASE)
    assert c.post("/api/partner", json=dict(token=token, action="read")).json()["state"] == "withdrawn"
    store.cleanup(FIRST + 1801 + TTL)
    assert partners.invitation_status(store) == []
    with pytest.raises(ValueError, match="opt-out"):
        partners.invite(store, **BASE)


def test_expiry_and_decline(store, pilot):
    token = pilot["link"].split("#")[1]
    with pytest.raises(ValueError, match="expired"):
        partners.choose(store, partners.Choice(token=token, action="read"), NOW + 86400 + 900)
    partners.choose(store, partners.Choice(token=token, action="decline"), NOW)
    with pytest.raises(ValueError, match="opt-out"):
        ops.approve(store, PLACE, TO, SITE, REF, [], "14:00", "14:30", "12345")
    with pytest.raises(ValueError, match="opt-out"):
        partners.invite(store, **(BASE | {"place": list(PLACES)[1]}))
    assert not ops.audit(store)["eligible_partners"]


def test_partner_page_mobile(store, pilot):
    c = client(store)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
        page = browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
        page.set_default_timeout(6000)
        seen = []

        def handle(route):
            r = route.request
            seen.append(r.url)
            if not r.url.startswith(SITE + "/") or "/api/bootstrap" in r.url or "/api/requests" in r.url:
                route.abort()
                return
            headers = {
                k: v
                for k, v in r.headers.items()
                if k in {"content-type", "origin", "x-tablecall", "sec-fetch-site"}
            }
            res = c.request(r.method, r.url, content=r.post_data_buffer, headers=headers)
            route.fulfill(status=res.status_code, headers=dict(res.headers), body=res.content)

        page.route("**/*", handle)
        page.goto(pilot["link"], wait_until="networkidle")
        accept = page.get_by_role("button", name="Allow one call")
        assert accept.is_disabled()
        assert "#" not in page.url
        assert all(
            pilot["link"].split("#")[1] not in url and "/api/requests" not in url and "/api/bootstrap" not in url
            for url in seen
        )
        assert page.locator("body").evaluate("e=>e.scrollWidth") == 390
        if output := os.getenv("SCREENSHOTS"):
            page.evaluate("""()=>{const tag=document.createElement('div');tag.textContent='UI TEST ONLY  /  NO INVITATION SENT';
            tag.style.cssText='background:#142b58;color:white;text-align:center;padding:12px;font-size:13px;font-weight:700';document.body.prepend(tag)}""")
            page.screenshot(path=Path(output) / "invitation.png", full_page=True)
        page.locator("input[type=radio]").first.check()
        assert accept.is_disabled()
        page.locator("input[type=checkbox]").check()
        accept.click()
        page.get_by_text("Thanks for choosing a time.").wait_for()
        assert not ops.audit(store)["eligible_partners"]
        page.get_by_text("Withdraw permission").click()
        page.get_by_text("Confirm opt-out").click()
        page.get_by_text("Permission withdrawn.").wait_for()
        assert not ops.audit(store)["attempts"]
        browser.close()


def test_contact_stays_bound_to_original_listing(store, pilot, monkeypatch):
    token = pilot["link"].split("#")[1]
    c = client(store)
    req = dict(token=token, action="accept", agree=True, slot=FIRST)
    original = PLACES[PLACE]
    monkeypatch.setitem(PLACES, PLACE, {**original, "record": "changed"})
    assert c.post("/api/partner", json=req).status_code == 409
    monkeypatch.setitem(PLACES, PLACE, original)
    assert c.post("/api/partner", json=req).is_success
    monkeypatch.delitem(PLACES, PLACE)
    with pytest.raises(ValueError):
        partners.activate(store, pilot["id"], REF)
    read = c.post("/api/partner", json=dict(token=token, action="read")).json()
    assert read["name"] == original["name"]
    assert c.post("/api/partner", json=dict(token=token, action="withdraw")).json()["state"] == "withdrawn"
