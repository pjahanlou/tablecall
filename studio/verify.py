"""Public Instagram playback in a fresh signed-out browser with no account or access token.
Requires development dependencies and Chromium. Never bypass a challenge or login gate.
"""

from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import Error, sync_playwright

from .instagram import Problem, clean_link
from .links import public_links, validate


def inspect(browser, row, username):
    link = clean_link(row["permalink"])
    result = {
        "code": row["code"],
        "permalink": link,
        "media_id": row["media_id"],
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "playback": None,
    }
    # Loading a post or seeing a still image cannot demonstrate public playback.
    with browser.new_context(viewport={"width": 1280, "height": 900}) as context:
        page = context.new_page()
        try:
            response = page.goto(link, wait_until="domcontentloaded", timeout=30000)
            if not response or not response.ok:
                return dict(result, reason="No public page response")
            if clean_link(page.url).rstrip("/") != link.rstrip("/"):
                return dict(result, reason="Redirected away from the Reel")
            canonical = page.locator('link[rel="canonical"]')
            if canonical.count() and clean_link(canonical.first.get_attribute("href")).rstrip("/") != link.rstrip(
                "/"
            ):
                return dict(result, reason="Different canonical link")
            # Check authorship and caption within one visible article. Ignore recommendation carousels.
            marker = re.compile(r"\bcode\s+" + re.escape(row["code"]) + r"\b", re.I)
            article = (
                page.locator("article:visible")
                .filter(has_text=marker)
                .filter(
                    has=page.locator(f'a[href="/{username}/"],a[href="https://www.instagram.com/{username}/"]')
                )
            )
            video = article.locator("video:visible")
            video.wait_for(state="visible", timeout=15000)
            if page.get_by_role("dialog").count() or article.count() != 1:
                return dict(result, reason="Dialog, login or ambiguous article")
            first = video.evaluate("""async el=>{
                el.muted=true;
                await Promise.race([el.play(),new Promise((_,reject)=>setTimeout(()=>reject('timeout'),5000))]);
                return el.currentTime;
            }""")
            page.wait_for_function(
                """([el,first])=>el.isConnected && !el.paused && el.readyState>=2 && el.currentTime-first>=2 && el.videoWidth>0""",
                arg=[video.element_handle(), first],
                timeout=11000,
            )
            raw = video.evaluate(
                "v=>({position:v.currentTime,duration:v.duration,width:v.videoWidth,height:v.videoHeight})"
            )
            if abs(raw["duration"] - row["seconds"]) > 1 or raw["width"] >= raw["height"]:
                return dict(result, reason="Unexpected format or duration")
            if (
                page.get_by_role("dialog").count()
                or clean_link(page.url).rstrip("/") != link.rstrip("/")
                or not video.is_visible()
            ):
                return dict(result, reason="Playback obscured or moved")
            return dict(result, playback=True, initial_seconds=first, **raw)
        except (Error, Problem, TypeError, ValueError):
            return dict(result, reason="Could not verify signed-out playback")


def verify(store=None, *, manifest=None):
    selection = validate(manifest) if manifest is not None else public_links(store)
    if not selection["reels"]:
        return {"status": "No Instagram permalinks available", "checks": []}
    name = selection["username"]
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
        results = [inspect(browser, row, name) for row in selection["reels"]]
        browser.close()
    return {
        "status": "Three publicly playable" if sum(r["playback"] is True for r in results) == 3 else "Incomplete",
        "username": name,
        "checks": results,
        "scope": "Visible video advanced for at least two seconds in a new signed-out browser at the recorded time. A check can contribute to platform metrics.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--links", type=Path, help="JSON from python -m studio links. Does not need a database.")
    args = parser.parse_args()
    try:
        if args.links:
            if args.links.stat().st_size > 8192:
                raise Problem("Oversize link manifest")
            result = verify(manifest=json.loads(args.links.read_text()))
        else:
            from tablecall.store import Store

            result = verify(Store())
    except (OSError, ValueError, Problem):
        raise SystemExit("Cannot use this link export. Check the file and source.") from None
    print(json.dumps(result, indent=2))
    if result["status"] != "Three publicly playable":
        raise SystemExit(1)
