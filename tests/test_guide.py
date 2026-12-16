"""Run against a local copy of the exact GitHub Pages output. No external calls."""

import os
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest
from playwright.sync_api import sync_playwright

from ops.offline import write
from tablecall.questions import Selection, questions
from tablecall.store import PLACES, ROOT


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass


def test_portable_file_is_self_contained(tmp_path):
    target = tmp_path / "Tablecall guide.html"
    write(target)
    first = target.read_bytes()
    write(target)
    assert target.read_bytes() == first
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
        p = b.new_page(viewport={"width": 360, "height": 760}, reduced_motion="reduce")
        p.set_default_timeout(6000)
        p.context.set_offline(True)
        problems = []
        p.on("pageerror", lambda e: problems.append(str(e)))
        p.on("request", lambda r: problems.append(r.url[:80]) if r.url.startswith("http") else None)
        # Read the complete artifact with networking disabled. Managed Chromium can
        # block file:// navigation independently of the document's own contents.
        p.set_content(target.read_text(), wait_until="load")
        p.locator(".restaurant").first.click()
        assert p.locator("dialog .record").is_visible()
        p.get_by_text("Peanuts", exact=True).click()
        p.get_by_text("Review questions").click()
        p.get_by_text("Show questions to staff").click()
        assert "Peanuts" in p.locator(".staffcard").inner_text()
        assert p.locator(".staffcard li").count() == 3
        notices = p.locator("#third-party-notices").evaluate("el=>el.content.textContent")
        files = list((ROOT / "web/public/licenses").glob("*.txt"))
        assert files and all(file.read_text().strip() in notices for file in files)
        assert not problems
        b.close()


@pytest.fixture(scope="module")
def url(tmp_path_factory):
    root = tmp_path_factory.mktemp("guide")
    assert (ROOT / "web/guide/index.html").exists(), "Run ops/build-guide.sh first"
    (root / "tablecall").symlink_to(ROOT / "web/guide", target_is_directory=True)
    server = ThreadingHTTPServer(("127.0.0.1", 0), lambda *a, **kw: Quiet(*a, directory=root, **kw))
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{server.server_port}/tablecall/"
    server.shutdown()
    t.join()
    server.server_close()


def axe(p):
    p.add_script_tag(path=str(ROOT / "web/node_modules/axe-core/axe.min.js"))
    issues = p.evaluate(
        """async()=> (await axe.run(document,{runOnly:{type:"tag",values:["wcag2a","wcag2aa","wcag21a","wcag21aa"]}})).violations.map(x=>[x.id,x.nodes.map(n=>n.target).slice(0,3)])"""
    )
    assert not issues, issues


@pytest.mark.parametrize("width", [320, 390, 768, 1440])
def test_guide(url, width):
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
        p = b.new_page(
            viewport={"width": width, "height": 790},
            reduced_motion="reduce",
            permissions=["clipboard-read", "clipboard-write"],
        )
        p.set_default_timeout(4000)
        errors, reqs = [], []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.on("request", lambda q: reqs.append((q.method, q.url)))
        p.on("response", lambda r: errors.append(r.url) if r.status >= 400 else None)
        p.goto(url, wait_until="networkidle")
        assert p.locator("body").evaluate("e=>e.scrollWidth") == width
        assert p.locator(".count h2").inner_text() == "100 restaurants"
        if width == 390:
            axe(p)
        for area in ["Mission District", "Marina", "Inner Sunset", "North Beach"]:
            p.get_by_role("button", name=area, exact=True).click()
            assert p.locator(".count h2").inner_text() == "25 restaurants"
        p.get_by_role("button", name="All areas").click()
        p.locator("input[type=search]").fill("tonys")
        assert p.locator(".count h2").inner_text() == "2 restaurants"
        p.locator(".like").first.click()
        p.reload(wait_until="networkidle")
        assert p.locator(".like").nth(1).get_attribute("aria-pressed") == "true"
        p.locator(".restaurant").first.click()
        if width == 390:
            axe(p)
        p.get_by_text("Peanuts", exact=True).click()
        p.get_by_text("Tree nuts", exact=True).click()
        p.get_by_text("Dish or ingredient").click()
        p.locator("#dish").fill("chicken tacos")
        p.get_by_text("Review questions").click()
        p.get_by_text("Copy questions", exact=True).click()
        expect = questions(
            Selection(
                place=next(iter(PLACES)),
                scope="dish",
                dish="chicken tacos",
                allergens=["Peanuts", "Tree nuts"],
                topics=["ingredients", "accommodations", "cross_contact"],
            )
        )
        p.get_by_text("Copied", exact=True).wait_for()
        assert [q["question"] for q in expect] == p.locator(".question p").all_inner_texts()
        assert expect[-1]["question"] in p.evaluate("navigator.clipboard.readText()")
        if width == 390:
            axe(p)
        assert p.locator("dialog").evaluate("e=>e.scrollWidth<=e.clientWidth")
        p.keyboard.press("Escape")
        assert not p.locator("dialog").is_visible()
        assert not errors, errors
        assert all(
            m == "GET" and path.startswith(url) and "chicken%20tacos" not in path and "/api/" not in path
            for m, path in reqs
        ), reqs
        b.close()


def test_memory_only_choices_and_card(url):
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
        p = b.new_page(viewport={"width": 390, "height": 900}, reduced_motion="reduce")
        p.set_default_timeout(6000)
        p.goto(url, wait_until="networkidle")
        p.locator(".restaurant").first.click()
        p.get_by_role("button", name="Peanuts", exact=True).click()
        p.get_by_role("button", name="Tree nuts", exact=True).click()
        p.get_by_text("Dish or ingredient").click()
        p.locator("#dish").fill("tacos")
        p.get_by_text("Shared fryers & cooking oil").click()
        assert p.get_by_label("Package warnings & supplier labels").is_disabled()
        p.get_by_label("Changes the kitchen can make").uncheck()
        p.get_by_label("Package warnings & supplier labels").check()
        p.get_by_text("Reuse these allergies", exact=False).click()
        p.get_by_text("Review questions").click()
        p.get_by_text("Show questions to staff").click()
        assert len(p.locator(".staffcard li").all()) == 4
        assert "tacos" in p.locator(".staffcard").text_content()
        assert "supplier notes for tacos" in p.locator(".staffcard").text_content()
        assert "Peanuts · Tree nuts" in p.locator(".staffcard").inner_text()
        axe(p)
        if out := os.getenv("SCREENSHOTS"):
            from pathlib import Path

            dest = Path(out)
            dest.mkdir(exist_ok=True, parents=True)
            p.screenshot(path=dest / "staff-card.png")
        p.get_by_text("Back to questions").click()
        p.keyboard.press("Escape")
        assert p.get_by_text("Clear choices").is_visible()
        p.locator(".restaurant").nth(1).click()
        assert p.locator('button[aria-pressed="true"]').filter(has_text="Peanuts").count() == 1
        assert not p.locator("#dish").count()
        assert p.get_by_label("Shared fryers & cooking oil").is_checked()
        assert "tacos" not in p.locator("dialog").inner_text()
        p.keyboard.press("Escape")
        assert p.evaluate("Object.keys(localStorage).length+Object.keys(sessionStorage).length") == 0
        p.reload(wait_until="networkidle")
        assert not p.get_by_text("Clear choices").count()
        p.locator(".restaurant").nth(1).click()
        assert p.get_by_role("button", name="Peanuts", exact=True).get_attribute("aria-pressed") == "false"
        assert not p.get_by_label("Shared fryers & cooking oil").is_checked()
        b.close()


def test_public_guide_offline_without_private_storage(url):
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
        p = b.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
        p.set_default_timeout(8000)
        p.goto(url)
        p.wait_for_function("navigator.serviceWorker.controller !== null")
        p.locator(".hamburger").click()
        p.locator("dialog").get_by_text("How it works", exact=True).click()
        p.get_by_text("Ready offline", exact=True).wait_for()
        p.keyboard.press("Escape")
        assert p.evaluate("navigator.serviceWorker.getRegistration().then(r => r.scope)") == url
        assert p.evaluate('document.querySelector("link[rel=manifest]").href') == url + "manifest.webmanifest"
        # Simulate an unrelated app sharing the Pages origin. Neither its data nor APIs belong to us.
        p.evaluate("localStorage.setItem('saved','{}')")
        p.locator(".like").first.click()
        p.locator(".restaurant").first.click()
        p.get_by_text("Tree nuts", exact=True).click()
        p.get_by_text("Dish or ingredient").click()
        p.locator("#dish").fill("unlisted private special")
        p.get_by_text("Reuse these allergies", exact=False).click()
        p.get_by_text("Review questions").click()
        p.get_by_text("Show questions to staff").click()
        assert "unlisted private special" in p.locator(".staffcard").text_content()
        p.context.set_offline(True)
        p.reload()
        p.locator(".restaurant").first.wait_for()
        assert p.locator(".count h2").inner_text() == "100 restaurants"
        assert p.locator(".like").first.get_attribute("aria-pressed") == "true"
        assert p.evaluate("localStorage.saved") == "{}"
        p.locator(".restaurant").first.click()
        assert "unlisted private special" not in p.locator("dialog").inner_text()
        assert p.get_by_role("button", name="Tree nuts", exact=True).get_attribute("aria-pressed") == "false"
        p.get_by_text("Peanuts", exact=True).click()
        p.get_by_text("Review questions").click()
        p.get_by_text("Show questions to staff").click()
        assert "Peanuts" in p.locator(".staffcard").inner_text()
        for suffix in ("directory.json?allergy=private", "../api/requests", "api/requests", "../"):
            assert not p.evaluate("s=>fetch(s).then(()=>true,()=>false)", suffix)
        keys = p.evaluate("""async()=> (await (await caches.open((await caches.keys())[0])).keys())
          .map(q=>q.url)""")
        assert url in keys and url + "directory.json" in keys and url + "brand/app-512.png" in keys
        assert all(k.startswith(url) and "?" not in k and "/api/" not in k for k in keys)
        assert "unlisted private" not in p.evaluate("JSON.stringify(localStorage)+JSON.stringify(sessionStorage)")
        assert not p.locator("img").first.evaluate("el=>el.naturalWidth===0")
        b.close()


@pytest.mark.parametrize("width", [320, 390, 768, 1440])
def test_choose_followups_privately_and_clear_old_context(url, width):
    from pathlib import Path

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
        page = browser.new_page(
            viewport={"width": width, "height": 844},
            permissions=["clipboard-read", "clipboard-write"],
            reduced_motion="reduce",
        )
        page.set_default_timeout(5600)
        page.goto(url, wait_until="networkidle")
        external = []
        page.on(
            "request",
            lambda r: (
                external.append(r.url) if "?" in r.url or "/api/" in r.url or not r.url.startswith(url) else None
            ),
        )
        page.context.set_offline(True)
        page.locator("button.restaurant").first.click()
        page.get_by_role("button", name="Peanuts", exact=True).click()
        page.get_by_text("Dish or ingredient", exact=True).click()
        page.fill("#dish", "Tacos")
        assert page.locator(".followups input").count() == 2
        assert page.locator(".followups input:checked").count() == 0
        page.get_by_label("Changes the kitchen can make").uncheck()
        page.locator(".followups input").first.check()
        page.locator(".followups input").last.check()
        assert page.get_by_label("Ingredients & hidden sources").is_disabled()
        assert page.get_by_label("Shared fryers & cooking oil").is_disabled()
        assert page.locator("dialog").evaluate("e=>e.scrollWidth<=e.clientWidth")
        if width == 390:
            axe(page)
        folder = os.getenv("SCREENSHOTS")
        if folder:
            page.locator(".followups").evaluate("e=>e.scrollIntoView({block:'center'})")
            page.screenshot(path=Path(folder) / f"followup-{width}.png")
        page.get_by_text("Review questions", exact=True).click()
        page.get_by_text("Copy questions", exact=True).click()
        page.get_by_text("Copied", exact=True).wait_for()
        rendered = page.locator(".question p").all_inner_texts()
        assert len(rendered) == 4 and "salsa" in rendered[1] and "blender" in rendered[2]
        clipboard = page.evaluate("navigator.clipboard.readText()")
        assert all(q in clipboard for q in rendered)
        page.get_by_text("Show questions to staff", exact=True).click()
        assert page.locator(".staffcard li").all_inner_texts() == rendered
        if folder:
            page.screenshot(path=Path(folder) / f"staff-{width}.png")
        page.get_by_text("Back to questions").click()
        page.get_by_text("Edit choices").click()
        page.fill("#dish", "cookies")
        assert page.locator(".followups input:checked").count() == 0
        page.locator(".followups input").first.check()
        page.get_by_role("button", name="Peanuts", exact=True).click()
        assert not page.locator(".followups").count()
        assert page.get_by_label("Ingredients & hidden sources").is_enabled()
        page.get_by_role("button", name="Peanuts", exact=True).click()
        page.locator(".followups input").first.check()
        page.get_by_text("Whole kitchen", exact=True).click()
        assert not page.locator(".followups").count()
        page.get_by_text("Review questions", exact=True).click()
        assert (
            page.locator(".question").count() == 2 and "peanut butter" not in page.locator("dialog").inner_text()
        )
        assert not external
        assert page.evaluate("JSON.stringify([localStorage,sessionStorage])") == "[{},{}]"
        browser.close()
