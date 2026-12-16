"""Export only public campaign identifiers. No credentials, diners, counts, storage paths or upload links."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from .instagram import Problem, clean_link, read_setting, require_id
from .runtime import history


def public_links(store):
    published = sorted(
        (r for r in history(store) if r["state"] == "published" and r["permalink"] and r["published"]),
        key=lambda r: r["published"],
        reverse=True,
    )
    rows = [
        dict(
            code=r["code"],
            permalink=r["permalink"],
            media_id=r["media_id"],
            seconds=r["plan"]["seconds"],
            published=r["published"],
        )
        for r in published[:3]
    ]
    return validate(dict(username=read_setting(store, "studio-public-name") if rows else None, reels=rows))


def validate(data):
    if (
        not isinstance(data, dict)
        or set(data) != {"username", "reels"}
        or not isinstance(data["reels"], list)
        or len(data["reels"]) > 3
    ):
        raise Problem("Expected a public link export")
    name = data["username"]
    if data["reels"] and not (
        isinstance(name, str) and re.fullmatch(r"[a-z0-9_.]{1,30}", name) and "tablecall" in name
    ):
        raise Problem("Dedicated profile name missing")
    checked = []
    seen = set()
    for row in data["reels"]:
        if not isinstance(row, dict) or set(row) != {"code", "permalink", "media_id", "seconds", "published"}:
            raise Problem("Unexpected public link fields")
        code = row["code"]
        if (
            not isinstance(code, str)
            or not re.fullmatch(r"[a-z0-9]{1,14}-[a-z0-9]{1,9}", code)
            or type(row["seconds"]) is not int
            or row["seconds"] != 18
            or type(row["published"]) is not int
            or row["published"] <= 0
        ):
            raise Problem("Check the publication data")
        link = clean_link(row["permalink"])
        mid = require_id(row["media_id"])
        keys = {("code", code), ("id", mid), ("shortcode", urlsplit(link).path.strip("/").split("/")[-1])}
        if seen & keys:
            raise Problem("Duplicated Reel")
        seen.update(keys)
        checked.append(dict(row, permalink=link, media_id=mid))
    return dict(username=name if checked else None, reels=checked)
