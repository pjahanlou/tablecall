"""Capture just the public question builder in a new, isolated browser. No access to real calls or history."""

import os
import socket
import subprocess
import sys
import tempfile

from playwright.sync_api import sync_playwright

from tablecall.store import ROOT

from .library import IDS, SUBJECTS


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
                for code, subject in zip(IDS, SUBJECTS, strict=True):
                    if p.locator("dialog[open]").count():
                        p.keyboard.press("Escape")
                    p.locator("button.restaurant").first.click()
                    if not p.get_by_text(subject.avoid, exact=True).count():
                        p.locator("dialog fieldset").first.locator(".text").click()
                        p.get_by_text(subject.avoid, exact=True).click()
                        p.locator("dialog fieldset").first.locator(".text").click()
                    else:
                        p.get_by_text(subject.avoid, exact=True).click()
                    p.get_by_text("Specific dish", exact=True).click()
                    p.fill("#dish", subject.food.lower())
                    p.locator("fieldset").first.screenshot(path=out / f"{code}-allergy.png")
                    p.locator("fieldset").nth(1).screenshot(path=out / f"{code}-dish.png")
                    p.locator("fieldset").last.screenshot(path=out / "topics.png")
                b.close()
        finally:
            server.terminate()
            server.wait(timeout=15)


if __name__ == "__main__":
    capture()
