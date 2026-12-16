"""Check declared Instagram permalinks in a fresh public browser, without login, cookies or ad trackers of our own.
Run on a verification machine with Chromium and access to Instagram. Never bypass a challenge or login gate.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from urllib.parse import urlsplit

from playwright.sync_api import Error, sync_playwright

from tablecall.store import Store

from .instagram import clean_link
from .runtime import history


def inspect(browser, row):
    link = clean_link(row["permalink"])
    result = {
        "code": row["code"],
        "permalink": link,
        "media_id": row["media_id"],
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "playback": None,
    }
    # Failure to load is never evidence of zero views or of successful publishing.
    with browser.new_context(viewport={"width": 1280, "height": 900}) as context:
        page = context.new_page()
        try:
            response = page.goto(link, wait_until="domcontentloaded", timeout=30000)
            if not response or not response.ok:
                return dict(result, reason="No public page response")
            if urlsplit(page.url).path.strip("/") != urlsplit(link).path.strip("/"):
                return dict(result, reason="Redirected away from the Reel")
            canonical = page.locator('link[rel="canonical"]')
            if canonical.count() and clean_link(canonical.first.get_attribute("href")).rstrip("/") != link.rstrip(
                "/"
            ):
                return dict(result, reason="Different canonical link")
            # Do not count other suggested content. Require the announced code in the same article.
            article = page.locator("article").filter(has_text=row["code"].upper()).first
            video = article.locator("video").first
            video.wait_for(state="visible", timeout=15000)
            if page.get_by_role("dialog").count():
                return dict(result, reason="Dialog or login challenge")
            first = video.evaluate("""async el=>{
                el.muted=true;
                await Promise.race([el.play(),new Promise((_,reject)=>setTimeout(()=>reject('timeout'),5000))]);
                return el.currentTime;
            }""")
            page.wait_for_function(
                """([el,first])=>el.readyState>=2 && el.currentTime-first>1 && el.videoWidth>0""",
                arg=[video.element_handle(), first],
                timeout=10000,
            )
            raw = video.evaluate(
                "v=>({position:v.currentTime,duration:v.duration,width:v.videoWidth,height:v.videoHeight})"
            )
            if abs(raw["duration"] - row["plan"]["seconds"]) > 1 or raw["width"] >= raw["height"]:
                return dict(result, reason="Unexpected format or duration")
            return dict(result, playback=True, initial_seconds=first, **raw)
        except (Error, ValueError, TypeError):
            return dict(result, reason="Could not verify signed-out playback")


def verify(store):
    rows = [r for r in history(store) if r["state"] == "published" and r["permalink"]][:3]
    if not rows:
        return {"status": "No Instagram permalinks available", "checks": []}
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
        results = [inspect(browser, r) for r in rows]
        browser.close()
    return {
        "status": "Three publicly playable" if sum(r["playback"] is True for r in results) == 3 else "Incomplete",
        "checks": results,
    }


if __name__ == "__main__":
    result = verify(Store())
    print(json.dumps(result, indent=2))
    if result["status"] != "Three publicly playable":
        raise SystemExit(1)
