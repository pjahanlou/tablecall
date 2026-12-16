"""Studio controls for one persistent host. No daily prompt, paid language model or manual editor."""

import argparse
import json
import time
from datetime import date, datetime

from tablecall.store import SF, Store

from .evidence import evidence
from .instagram import Instagram, Problem
from .learning import insights
from .links import public_links
from .runtime import exclusive, history, prepare, publishing, serve, tick


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "action", choices=["draft", "report", "account", "tick", "serve", "launch", "links", "evidence"]
    )
    p.add_argument("--day", type=date.fromisoformat, help="Draft only. Default is the current Pacific day.")
    a = p.parse_args()
    if a.day and a.action != "draft":
        p.error("--day is only valid for draft")
    if a.action == "serve":
        return serve()
    s = Store()
    if a.action == "account":
        g = Instagram(s)
        print("Authenticated account @" + g.name + " · publishing switch " + ("on" if publishing() else "off"))
        from tablecall.calls import origin

        print(
            "Profile website · "
            + ("not reported" if not g.website else "matches /ig" if g.website == origin() + "/ig" else "mismatch")
        )
        return
    if a.action == "links":
        print(json.dumps(public_links(s), indent=2))
        return
    if a.action == "evidence":
        print(json.dumps(evidence(s), indent=2, ensure_ascii=False))
        return
    if a.action == "report":
        print(json.dumps(insights(history(s)), indent=2, ensure_ascii=False))
        return
    with exclusive(s):
        if a.action == "draft":
            prepare(s, (a.day or datetime.now(SF).date()).isoformat())
        elif a.action == "tick":
            tick(s)
        elif a.action == "launch":
            if not publishing():
                raise Problem("Complete the live checklist before using launch")
            launch_day = datetime.now(SF).date()
            for i in range(60):
                if datetime.now(SF).date() != launch_day:
                    raise Problem("Daily window ended. Check the current batch before launching.")
                tick(s, launch=True)
                rows = [r for r in history(s) if r["day"] == datetime.now(SF).date().isoformat()]
                if len(rows) == 3 and all(r["state"] == "published" for r in rows):
                    break
                if any(r["issue"] for r in rows):
                    raise Problem("Check Studio issues before continuing")
                time.sleep(30)
            else:
                raise Problem("Launch incomplete. Use report to inspect state.")
    print(
        json.dumps(
            [
                {k: r[k] for k in ("code", "day", "state", "issue", "permalink", "checksum")}
                for r in history(s)[:6]
            ],
            indent=2,
        )
    )


if __name__ == "__main__":
    try:
        main()
    except Problem as e:
        raise SystemExit(str(e)) from None
