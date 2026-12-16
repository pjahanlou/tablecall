"""Export the public, device-only guide. No service credentials, numbers, or diner data."""

import base64
import hashlib
import json
from types import SimpleNamespace

from ops.guide_brand import render
from tablecall.followups import EXAMPLES
from tablecall.questions import questions
from tablecall.store import ALLERGENS, PLACES, ROOT, TOPICS


def data():
    result = dict(
        places=[dict(id=k, **v, verified=None, available=None, dishes=[]) for k, v in PLACES.items()],
        allergens=ALLERGENS,
        examples=EXAMPLES,
    )
    for scope in ["dish", "kitchen"]:
        result[scope] = questions(
            SimpleNamespace(dish="DISHNAME" if scope == "dish" else "", allergens=["ALLERGYLIST"], topics=TOPICS)
        )
    return result


def release(root):
    render(root)
    doc = root / "index.html"
    html = doc.read_text().replace(
        "Request a call at participating locations. ", "Copy your questions from this device. "
    )
    metadata = """<link rel="manifest" href="/tablecall/manifest.webmanifest">
<link rel="apple-touch-icon" href="/tablecall/brand/app-180.png">
<meta name="referrer" content="no-referrer">
<meta property="og:type" content="website">
<meta property="og:url" content="https://pjahanlou.github.io/tablecall/">
<meta property="og:title" content="Tablecall · Food allergies? Ask the kitchen.">
<meta property="og:description" content="Prepare questions about a dish, ingredients and cross-contact at 100 San Francisco restaurants.">
<meta property="og:image" content="https://pjahanlou.github.io/tablecall/brand/share.jpg">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="Tablecall allergy question guide for San Francisco">
<meta name="twitter:card" content="summary_large_image">"""
    doc.write_text(html.replace("</head>", metadata + "\n</head>"))
    manifest = {
        "name": "Tablecall · SF allergy questions",
        "short_name": "Tablecall",
        "id": "./",
        "scope": "./",
        "start_url": "./",
        "display": "standalone",
        "theme_color": "#fffaf0",
        "background_color": "#fffaf0",
        "icons": [
            {
                "src": f"brand/app-{size}.png",
                "type": "image/png",
                "sizes": f"{size}x{size}",
                "purpose": "any maskable",
            }
            for size in (192, 512)
        ],
    }
    (root / "manifest.webmanifest").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    (root / "directory.json").write_text(json.dumps(data(), ensure_ascii=False))
    names = ["index.html", "phone.svg", "directory.json", "manifest.webmanifest"]
    for pattern in ("assets/*", "art/*.webp", "brand/*.png"):
        names.extend(sorted(f.relative_to(root).as_posix() for f in root.glob(pattern) if f.is_file()))
    digests = {
        name: "sha256-" + base64.b64encode(hashlib.sha256((root / name).read_bytes()).digest()).decode()
        for name in names
    }
    digests["./"] = digests["index.html"]
    worker = (root.parent / "guide-sw.js").read_text().replace("__PUBLIC_FILES__", json.dumps(digests))
    key = hashlib.sha256(worker.encode()).hexdigest()[:18]
    (root / "guide-sw.js").write_text(worker.replace("__RELEASE__", key))


if __name__ == "__main__":
    release(ROOT / "web" / "guide")
