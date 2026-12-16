"""Capture just the public question builder in a new, isolated browser. No access to real calls or history."""

import json
import os
import socket
import subprocess
import sys
import tempfile

from playwright.sync_api import sync_playwright

from tablecall.store import ROOT

from .library import IDS, SUBJECTS, allergy_screen, stories


def capture():
    out = ROOT / "studio" / "art" / "screens"
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as data, socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        server = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "tablecall.app:create_app",
                "--factory",
                "--port",
                str(port),
                "--no-access-log",
            ],
            env={**os.environ, "DATA_DIR": data, "CALLS_ENABLED": "no", "PUBLIC_ORIGIN": ""},
        )
        try:
            with sync_playwright() as pw:
                b = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
                p = b.new_page(
                    viewport={"width": 390, "height": 1800}, device_scale_factor=2, reduced_motion="reduce"
                )
                p.set_default_timeout(5000)
                p.goto(f"http://127.0.0.1:{port}/", wait_until="networkidle")
                geometry = {}
                point = """el=>{
                  const field=el.closest("fieldset").getBoundingClientRect(),rect=el.getBoundingClientRect()
                  return [((rect.x-field.x)+rect.width/2)/field.width,((rect.y-field.y)+rect.height/2)/field.height]
                }"""
                captures = dict(zip(IDS, SUBJECTS, strict=True))
                for i, edition, subject in stories():
                    captures.setdefault(allergy_screen(i, edition), subject)
                for code, subject in captures.items():
                    if p.locator("dialog[open]").count():
                        p.keyboard.press("Escape")
                    p.locator("button.restaurant").first.click()
                    if code == "oil":
                        p.locator("dialog fieldset").first.screenshot(path=out / "choose.png")
                        p.locator("dialog fieldset").nth(1).screenshot(path=out / "choose-dish.png")
                        geometry["dish"] = p.get_by_text("Dish or ingredient", exact=True).evaluate(point)
                    trigger = p.get_by_text(subject.avoid, exact=True)
                    if not trigger.count():
                        trigger = p.locator("dialog fieldset").first.locator(".text")
                    geometry[code] = {"chip": trigger.evaluate(point)}
                    if not p.get_by_text(subject.avoid, exact=True).count():
                        p.locator("dialog fieldset").first.locator(".text").click()
                        p.get_by_text(subject.avoid, exact=True).click()
                        p.locator("dialog fieldset").first.locator(".text").click()
                    else:
                        p.get_by_text(subject.avoid, exact=True).click()
                    if code not in IDS:
                        p.locator("fieldset").first.screenshot(path=out / f"{code}-allergy.png")
                        continue
                    p.get_by_text("Dish or ingredient", exact=True).click()
                    p.fill("#dish", subject.food.lower())
                    geometry[code]["text"] = p.locator("#dish").evaluate("""el=>{
                        const field=el.closest("fieldset").getBoundingClientRect(),rect=el.getBoundingClientRect()
                        const style=getComputedStyle(el)
                        const ctx=document.createElement("canvas").getContext("2d")
                        ctx.font=style.fontWeight+" "+style.fontSize+" "+style.fontFamily
                        const pad=parseFloat(style.paddingLeft)+parseFloat(style.borderLeftWidth)
                        const edges=Array.from({length:el.value.length+1},(_,i)=>
                           (rect.x-field.x+pad+ctx.measureText(el.value.slice(0,i)).width)/field.width)
                        return {edges, top:(rect.y-field.y)/field.height,bottom:(rect.bottom-field.y)/field.height}
                    }""")
                    p.locator("fieldset").first.screenshot(path=out / f"{code}-allergy.png")
                    p.locator("fieldset").nth(1).screenshot(path=out / f"{code}-dish.png")
                    if code == "oil":
                        p.locator("fieldset").last.screenshot(path=out / "topics.png")
                        geometry["fryer"] = p.get_by_label("Shared fryers & cooking oil").evaluate(point)
                        p.get_by_label("Shared fryers & cooking oil").check()
                        p.locator("fieldset").last.screenshot(path=out / "fryer-topics.png")
                (out / "geometry.json").write_text(json.dumps(geometry, indent=2) + "\n")
                b.close()
        finally:
            server.terminate()
            server.wait(timeout=15)


if __name__ == "__main__":
    capture()
