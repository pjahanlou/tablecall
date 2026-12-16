"""Make a portable, self-contained public guide. No server, third-party requests or health-data uploads."""

import base64
import json
import sys
from pathlib import Path

from tablecall.store import ROOT


def write(target):
    root = ROOT / "web" / "guide"

    def embed(p):
        t = {".webp": "image/webp", ".json": "application/json", ".woff2": "font/woff2", ".svg": "image/svg+xml"}[
            p.suffix
        ]
        return "data:" + t + ";base64," + base64.b64encode(p.read_bytes()).decode()

    css = next((root / "assets").glob("*.css")).read_text()
    bundle = next((root / "assets").glob("*.js")).read_text()
    for f in (root / "assets").glob("*.woff2"):
        css = css.replace("/tablecall/assets/" + f.name, embed(f))
    data = json.loads((root / "directory.json").read_text())
    art = {p.stem: embed(p) for p in (root / "art").glob("*.webp")}
    init = json.dumps(dict(directory=data, art=art, logo=embed(root / "phone.svg")), ensure_ascii=False).replace(
        "<", "\\u003c"
    )
    style = f"<style>{css}</style>"
    js = bundle.replace("</script", "<\\/script")
    doc = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; font-src data:; img-src data:; base-uri 'none'; form-action 'none'">
    <title>Tablecall · San Francisco question guide</title>{style}</head>
    <body><div id="root"></div><noscript>Please open in a browser with JavaScript enabled.</noscript>
    <script>window.localGuide={init}</script><script type="module">{js}</script></body></html>"""
    target.write_text(doc)


if __name__ == "__main__":
    write(Path(sys.argv[1]))
