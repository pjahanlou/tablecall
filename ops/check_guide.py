"""Exercise 100 journeys in the public local build, no real diner sessions or external calls."""

import argparse
import collections
import datetime as dt
import hashlib
import json
import os
import tempfile
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

from tablecall.followups import EXAMPLES
from tablecall.questions import Selection, questions
from tablecall.store import ALLERGENS, PLACES, ROOT


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        self.server.paths.append(self.path)
        super().do_GET()

    def do_POST(self):
        self.server.paths.append("Unexpected post")
        self.send_error(405)


def run(url, server, thread):
    totals = collections.Counter()
    seen = set()
    used = set()
    read = set()
    errors = []
    calls = server.paths
    topics = [
        "Ingredients & hidden sources",
        "Changes the kitchen can make",
        "Cross-contact on shared surfaces",
        "Shared fryers & cooking oil",
        "Package warnings & supplier labels",
    ]
    keys = ["ingredients", "accommodations", "cross_contact", "fryer", "labels"]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
        context = browser.new_context(
            viewport={"width": 320, "height": 728},
            has_touch=True,
            is_mobile=True,
            reduced_motion="reduce",
            locale="en-US",
        )
        page = context.new_page()
        page.set_default_timeout(5500)
        page.on("pageerror", lambda e: errors.append(type(e).__name__))
        page.goto(url, wait_until="networkidle")
        page.evaluate("navigator.serviceWorker.ready")
        page.wait_for_function("navigator.serviceWorker.controller !== null")
        context.set_offline(True)
        server.shutdown()
        thread.join()
        server.server_close()
        page.reload(wait_until="networkidle")
        initial = len(calls)
        page.locator(".restaurant").first.wait_for()
        for step in range(8):
            page.locator(".more.pill").tap()
        assert page.locator(".restaurant").count() == 100
        places = {v["name"]: k for k, v in PLACES.items()}

        def bounded(where):
            assert page.locator("dialog").evaluate("e=>e.scrollWidth<=e.clientWidth+1"), (
                where,
                page.locator("dialog").evaluate("e=>[e.scrollWidth,e.clientWidth]"),
            )
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")

        for i in range(100):
            if i == 50:
                page.set_viewport_size({"width": 390, "height": 844})
            page.locator(".restaurant").nth(i).tap()
            name = page.locator("dialog h2.heading").inner_text()
            key = places[name]
            assert key not in seen
            seen.add(key)
            addr = PLACES[key]
            assert addr["street"] in page.locator("dialog a.address").inner_text()
            assert (
                urlsplit(page.locator("details.record a").get_attribute("href")).query
                == "permit_number=" + addr["record"]
            )
            totals[addr["area"]] += 1
            choices = list(
                dict.fromkeys(
                    [ALLERGENS[i % 40]] + (["Peanuts", "Tree nuts", "Sunflower seeds"] if i % 5 == 0 else [])
                )
            )
            used.update(choices)
            if any(ALLERGENS.index(a) >= 10 for a in choices):
                page.get_by_role("button", name="More", exact=True).tap()
            for choice in choices:
                page.get_by_role("button", name=choice, exact=True).tap()
            dish = "" if i % 2 == 0 else ("roasted red pepper sauce" if i % 4 == 1 else "pesto")
            if dish:
                page.get_by_role("button", name="Dish or ingredient", exact=True).tap()
                page.locator("#dish").fill(dish)
            rest = [0, 1, 2, 3, 4]
            remove = i % 5
            rest.pop(remove)
            # Speak at most 4 questions. Make space before adding fryer/packaging topics.
            if remove <= 2:
                page.get_by_label(topics[remove], exact=True).uncheck()
            for n in rest:
                if n >= 3:
                    page.get_by_label(topics[n], exact=True).check()
            bounded((i, "form"))
            page.get_by_role("button", name="Review questions").tap()
            page.get_by_text("Review your questions", exact=True).wait_for()
            selected = [keys[x] for x in rest]
            read.update(selected)
            expected = [
                x["question"]
                for x in questions(
                    Selection(
                        place=key,
                        scope="dish" if dish else "kitchen",
                        dish=dish,
                        allergens=choices,
                        topics=selected,
                    )
                )
            ]
            got = page.locator(".question p").all_inner_texts()
            assert expected == got, (name, got, expected)
            assert "No call has been requested" in page.locator("dialog").inner_text()
            assert page.locator("dialog .warning").count() == 1
            assert page.locator("dialog a[href^='tel:']").count() == 0
            bounded((i, "review"))
            page.get_by_role("button", name="Show questions to staff").tap()
            assert page.locator(".staffcard li").all_inner_texts() == got
            assert page.locator(".staffcard h2").inner_text() == " · ".join(choices)
            bounded((i, "card"))
            page.keyboard.press("Escape")
            page.locator("dialog[open]").wait_for(state="detached")
            assert not errors, errors

        # A second pass uses a prewritten question pair for each exact food and
        # allergy. The list is editorial, independent of the historical venue.
        verified_pairs = set()
        for i, example in enumerate(EXAMPLES):
            if i % 27 == 0:
                page.set_viewport_size({"width": 320 if i % 2 else 390, "height": 844})
            page.locator(".restaurant").nth(i % 100).tap()
            place = places[page.locator("dialog h2.heading").inner_text()]
            if ALLERGENS.index(example["allergy"]) >= 10:
                page.get_by_role("button", name="More", exact=True).tap()
            page.get_by_role("button", name=example["allergy"], exact=True).tap()
            page.get_by_role("button", name="Dish or ingredient", exact=True).tap()
            page.locator(".dish-examples summary").tap()
            page.locator(".dish-examples").get_by_role("button", name=example["food"], exact=True).tap()
            assert page.locator("input#dish").input_value() == example["food"].lower()
            assert page.locator(".followups .check").all_inner_texts() == [
                q["question"] for q in example["questions"]
            ]
            assert not page.locator(".followups input:checked").count()
            page.get_by_label(topics[1], exact=True).uncheck()
            for j in range(2):
                page.locator(".followups .check").nth(j).tap()
            assert page.locator(".followups input:checked").count() == 2
            bounded((i, "followup"))
            page.get_by_role("button", name="Review questions").tap()
            page.get_by_text("Review your questions", exact=True).wait_for()
            expected = questions(
                Selection(
                    place=place,
                    scope="dish",
                    dish=example["food"].lower(),
                    allergens=[example["allergy"]],
                    topics=["ingredients", "cross_contact", *(q["topic"] for q in example["questions"])],
                )
            )
            got = page.locator(".question p").all_inner_texts()
            assert [q["question"] for q in expected] == got
            assert len(got) == 4
            bounded((i, "followup review"))
            page.get_by_role("button", name="Show questions to staff").tap()
            assert page.locator(".staffcard li").all_inner_texts() == got
            assert page.locator(".staffcard h2").inner_text() == example["allergy"]
            bounded((i, "followup card"))
            verified_pairs.add(tuple(got[1:3]))
            page.keyboard.press("Escape")
            page.locator("dialog[open]").wait_for(state="detached")
            assert not errors, errors
        assert len(verified_pairs) == 108
        assert not context.cookies()
        items = page.evaluate("JSON.stringify([localStorage,sessionStorage])")
        assert not any(x in items for x in ["Peanuts", "Tree nuts", "pesto", "roasted red pepper sauce"]), items
        assert initial == len(calls), calls[initial:]
        assert all(u.startswith("/tablecall/") and "?" not in u and "/api/" not in u for u in calls)
        assert len(used) == 40 and set(keys) == read and seen == set(PLACES)
        report = {
            "tested_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "index_sha256": hashlib.sha256((ROOT / "web/guide/index.html").read_bytes()).hexdigest(),
            "directory_sha256": hashlib.sha256((ROOT / "web/guide/directory.json").read_bytes()).hexdigest(),
            "scope": "Chromium with touch emulation at 320 and 390 CSS pixels. Local copy of the GitHub Pages release. Loaded once. The HTTP server was stopped and the browser switched offline before reload and all interactions. No real visitors or calls.",
            "chromium": browser.version,
            "places_opened": len(seen),
            "per_neighborhood": dict(totals),
            "different_allergen_choices": len(used),
            "topics_covered": sorted(read),
            "whole_kitchen_paths": 50,
            "dish_or_ingredient_paths": 50,
            "matched_address_and_source_for_each": True,
            "reviewed_prompts_matching_server_templates": 4 * len(seen),
            "cards_matching_review": len(seen),
            "additional_followup_cards": len(verified_pairs),
            "distinct_selected_followup_pairs": len(verified_pairs),
            "total_matched_questions": 4 * (len(seen) + len(verified_pairs)),
            "requests_reaching_server_after_offline_reload": len(calls) - initial,
            "js_errors": len(errors),
            "cookies_after_check": 0,
            "limits": "Cases rotate choices, not all combinations. This does not validate Safari, assistive technology hardware, public HTTP reachability, restaurant participation or comprehension.",
        }

        browser.close()
        return report


def check():
    if not __debug__:
        raise RuntimeError("Assertions must be enabled")
    if not (ROOT / "web/guide/directory.json").is_file():
        raise RuntimeError("Run ops/build-guide.sh before checking the public guide")
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "tablecall").symlink_to(ROOT / "web/guide", target_is_directory=True)
        server = ThreadingHTTPServer(("127.0.0.1", 0), lambda *a, **kw: Handler(*a, directory=folder, **kw))
        server.paths = []
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            return run(f"http://127.0.0.1:{server.server_port}/tablecall/", server, thread)
        finally:
            if thread.is_alive():
                server.shutdown()
                thread.join()
            server.server_close()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, help="Create a new JSON report at this path")
    args = cli.parse_args()
    if args.out and args.out.exists():
        raise SystemExit("Choose a new report path")
    output = json.dumps(check(), indent=2)
    if args.out:
        with args.out.open("x") as f:
            f.write(output + "\n")
    print(output)
