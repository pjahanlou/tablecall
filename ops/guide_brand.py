"""Render the public guide's launcher icons and link card from the app's own artwork."""

import base64
import os

from playwright.sync_api import sync_playwright


def uri(path, kind):
    return f"data:{kind};base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def render(root):
    target = root / "brand"
    target.mkdir(exist_ok=True)

    def font(name):
        return uri(next((root / "assets").glob(name + "*.woff2")), "font/woff2")

    logo = uri(root / "phone.svg", "image/svg+xml")
    phone = uri(root / "art/phone.webp", "image/webp")
    with sync_playwright() as browser:
        b = browser.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
        page = b.new_page(viewport={"width": 1200, "height": 630})
        page.context.set_offline(True)
        page.set_content(f"""<style>
            body{{margin:0;background:#fffaf0;display:grid;place-items:center;height:100vh}}
            img{{width:69vw}}
            </style><img src="{logo}" alt="">""")
        for size in (180, 192, 512):
            page.set_viewport_size({"width": size, "height": size})
            page.screenshot(path=target / f"app-{size}.png")
        page.set_viewport_size({"width": 1200, "height": 630})
        page.set_content(f"""<!doctype html><meta charset="utf-8"><style>
           @font-face{{font-family:F;src:url({font("fraunces-latin-full-normal")})}}
           @font-face{{font-family:I;src:url({font("fraunces-latin-full-italic")})}}
           @font-face{{font-family:S;src:url({font("dm-sans")})}}
           body{{background:#fffaf0;color:#292219;margin:0;padding:65px 78px;font:650 54px/1 F}}
           header{{display:flex;gap:12px;letter-spacing:-3px;align-items:center}}
           header img{{width:64px}}
           h1{{letter-spacing:-4px;margin:87px 0 72px;font:630 98px/1.04 F}}
           em{{color:#c93215;font:600 96px/1.05 I;word-spacing:6px;letter-spacing:-3px}}
           footer{{font:600 29px S;letter-spacing:-.7px}}
           .phone{{position:absolute;width:455px;right:40px;top:166px}}
           </style><header><img src="{logo}" alt="">Tablecall</header>
           <h1>Food allergies?<br><em>Ask the kitchen.</em></h1>
           <img class="phone" src="{phone}" alt="">
           <footer>Question guide  &nbsp; / &nbsp;  San Francisco</footer>""")
        page.evaluate("document.fonts.ready")
        assert page.evaluate("document.body.scrollWidth<=1200 && document.body.scrollHeight<=630")
        page.screenshot(path=target / "share.jpg", quality=92)
        b.close()
