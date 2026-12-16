"""Instagram API with Instagram Login. One explicitly named professional account, no personal account fallback."""

from __future__ import annotations

import math
import os
import re
import time
from datetime import datetime
from urllib.parse import urlsplit

import httpx

from tablecall.calls import origin
from tablecall.store import DAY

from .learning import METRICS

GRAPH = "https://graph.instagram.com"


class Problem(Exception):
    """May be logged. Never include HTTP body, URLs containing tokens, or provider messages."""


def configured():
    return bool(os.getenv("IG_ACCESS_TOKEN") and os.getenv("IG_USER_ID") and os.getenv("IG_USERNAME"))


def read_setting(store, name):
    with store.db() as c:
        row = c.execute("SELECT value FROM runtime WHERE key=?", (name,)).fetchone()
    return row[0] if row else None


def setting(store, name, value):
    with store.db(True) as c:
        c.execute("INSERT OR REPLACE INTO runtime VALUES(?,?)", (name, value))


def clean_link(link):
    if not isinstance(link, str) or len(link) > 512:
        raise Problem("Missing Instagram permalink")
    try:
        u = urlsplit(link)
    except ValueError:
        raise Problem("Invalid Instagram permalink") from None
    if (
        u.scheme != "https"
        or u.netloc not in ("www.instagram.com", "instagram.com")
        or not re.fullmatch("/(?:reel|p)/[A-Za-z0-9_-]+/?", u.path)
    ):
        raise Problem("Missing Instagram permalink")
    return "https://www.instagram.com" + u.path


def require_id(value):
    if not re.fullmatch("[0-9]{4,32}", str(value)):
        raise Problem("Invalid Instagram ID")
    return str(value)


class Instagram:
    def __init__(self, store, now=None):
        if not configured():
            raise Problem("Instagram credentials unavailable")
        self.store = store
        self.uid = require_id(os.environ["IG_USER_ID"])
        self.name = os.environ["IG_USERNAME"].lstrip("@").lower()
        if "tablecall" not in self.name or not re.fullmatch("[a-z0-9_.]{1,30}", self.name):
            raise Problem("Expected a dedicated Tablecall account")
        profile = store.digest("instagram-account", self.uid, self.name)
        if read_setting(store, "studio-account") not in (None, profile):
            raise Problem("This volume belongs to another Instagram profile. Publishing blocked.")
        v = os.getenv("IG_VERSION", "v27.0")
        if not re.fullmatch("v[0-9]{2}\\.[0-9]", v):
            raise Problem("Invalid Graph API version")
        self.api = GRAPH + "/" + v
        # Meta's IG-only SDK uses /mediapublish. Keep a reviewed API spelling configurable,
        # never try both endpoints when a POST has an ambiguous outcome.
        self.edge = os.getenv("IG_PUBLISH_EDGE", "mediapublish")
        if self.edge not in {"mediapublish", "media_publish"}:
            raise Problem("Invalid Instagram publishing path")
        self.token = os.environ["IG_ACCESS_TOKEN"]
        self.binding = store.digest(self.uid, self.token)
        now = now or int(time.time())
        entry = read_setting(store, "ig-token")
        data = store.unpack({"payload": entry.encode()}) if entry else {}
        if data.get("binding") == self.binding:
            self.token = data["token"]
        else:
            data = {"refresh": now + 2 * DAY, "token": self.token, "binding": self.binding}
        if now >= data["refresh"]:
            obj = self._call(
                "GET",
                "/refresh_access_token",
                params={"grant_type": "ig_refresh_token", "access_token": self.token},
                refresh=True,
            )
            if (
                not isinstance(obj.get("access_token"), str)
                or not obj.get("access_token")
                or type(obj.get("expires_in")) is not int
                or obj["expires_in"] < 60
            ):
                raise Problem("Token refresh failed")
            self.token = obj["access_token"]
            data.update(token=self.token, refresh=now + min(30 * DAY, int(obj["expires_in"] * 0.65)))
        account = self._call("GET", "/me", params={"fields": "user_id,username,account_type,website"})
        if str(account.get("user_id")) != self.uid or str(account.get("username", "")).lower() != self.name:
            raise Problem("Instagram account mismatch. Publishing blocked.")
        if account.get("account_type") not in {"BUSINESS", "MEDIA_CREATOR", "CREATOR"}:
            raise Problem("Could not verify a professional account. Publishing blocked.")
        self.website = str(account.get("website") or "").strip().rstrip("/")
        # Keep the ledger bound to one identity. A replacement token for the same profile is allowed.
        with store.db(True) as c:
            c.execute("INSERT OR IGNORE INTO runtime VALUES('studio-account',?)", (profile,))
            if c.execute("SELECT value FROM runtime WHERE key='studio-account'").fetchone()[0] != profile:
                raise Problem("This volume belongs to another Instagram profile. Publishing blocked.")
            c.execute("INSERT OR REPLACE INTO runtime VALUES('studio-public-name',?)", (self.name,))
            c.execute("INSERT OR REPLACE INTO runtime VALUES('ig-token',?)", (store.pack(data).decode(),))

    def _call(self, method, path, params=None, data=None, refresh=False):
        try:
            res = httpx.request(
                method,
                (GRAPH if refresh else self.api) + path,
                params=params,
                data=data,
                headers={} if refresh else {"Authorization": "Bearer " + self.token},
                timeout=22,
            )
            obj = res.json()
            if not isinstance(obj, dict) or not res.is_success or "error" in obj:
                err = obj.get("error") if isinstance(obj, dict) else {}
                code = str((err or {}).get("code", "unknown")) if isinstance(err, dict) else "unknown"
                raise Problem(f"Instagram HTTP {res.status_code} / API {code if code.isdigit() else 'unknown'}")
            return obj
        except (httpx.HTTPError, ValueError) as e:
            raise Problem("Instagram unavailable: " + type(e).__name__) from None

    def preflight(self, url):
        if not re.fullmatch("https://[a-zA-Z0-9.-]+", origin()):
            raise Problem("Missing public HTTPS origin")
        if self.website and self.website != origin() + "/ig":
            raise Problem("Profile website differs from the confirmed landing page. Publishing blocked.")
        try:
            health = httpx.get(origin() + "/health", timeout=15)
            if not health.is_success or not health.json()["worker"]:
                raise Problem("Diner app unhealthy")
            page = httpx.get(origin() + "/ig", timeout=15)
            if page.status_code != 200 or "Tablecall" not in page.text:
                raise Problem("Profile landing page unavailable")
            check = httpx.get(url, headers={"Range": "bytes=0-511"}, timeout=20)
            if (
                not check.is_success
                or "video/mp4" not in check.headers.get("content-type", "")
                or check.content[4:8] != b"ftyp"
            ):
                raise Problem("Reel source URL unavailable")
        except (httpx.HTTPError, ValueError, KeyError):
            raise Problem("Public app preflight failed") from None

    def container(self, url, caption):
        data = {
            "media_type": "REELS",
            "video_url": url,
            "caption": caption,
            "share_to_feed": "true",
            "thumb_offset": "1000",
            "is_ai_generated": "true",
        }
        return require_id(self._call("POST", "/" + self.uid + "/media", data=data).get("id"))

    def status(self, key):
        return self._call("GET", "/" + require_id(key), params={"fields": "status_code"}).get("status_code")

    def publish(self, key):
        return require_id(
            self._call("POST", "/" + self.uid + "/" + self.edge, data={"creation_id": require_id(key)}).get("id")
        )

    def details(self, mid, code):
        data = self._call(
            "GET",
            "/" + require_id(mid),
            params={"fields": "id,media_type,media_product_type,permalink,timestamp,caption,username"},
        )
        if (
            str(data.get("id")) != mid
            or data.get("media_type") != "VIDEO"
            or data.get("media_product_type") != "REELS"
            or data.get("username", "").lower() != self.name
            or ("code " + code.upper() + ".") not in data.get("caption", "")
        ):
            raise Problem("Media identity check failed")
        try:
            created = int(datetime.fromisoformat(data["timestamp"]).timestamp())
        except (ValueError, KeyError, TypeError):
            raise Problem("Publication timestamp missing") from None
        return clean_link(data.get("permalink")), created

    def reconcile(self, code):
        data = self._call(
            "GET", "/" + self.uid + "/media", params={"fields": "id,caption,media_product_type", "limit": 50}
        )
        hits = [
            require_id(v["id"])
            for v in data.get("data", [])
            if v.get("media_product_type") == "REELS" and ("code " + code.upper() + ".") in v.get("caption", "")
        ]
        if len(hits) != 1:
            raise Problem("Publish outcome unknown. Inspect account before any retry.")
        return hits[0]

    def metrics(self, mid):
        result = {}

        def query(names):
            try:
                rows = self._call("GET", "/" + require_id(mid) + "/insights", params={"metric": ",".join(names)})[
                    "data"
                ]
            except Problem as e:
                # Unsupported metric names vary by account. Bisect bad requests, never flood on rate/auth errors.
                if "API 100" not in str(e):
                    raise
                if len(names) > 1:
                    split = len(names) // 2
                    query(names[:split])
                    query(names[split:])
                return
            except KeyError:
                raise Problem("Insights missing") from None
            for item in rows:
                values = item.get("values", [])
                value = values[-1].get("value") if values else (item.get("total_value") or {}).get("value")
                if (
                    item.get("name") in names
                    and type(value) in (int, float)
                    and 0 <= value <= 1e18
                    and math.isfinite(value)
                ):
                    result[item["name"]] = value

        query(METRICS)
        if not result:
            raise Problem("No metrics returned")
        return result
