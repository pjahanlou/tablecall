"""Verify the diversity of unobserved plans. Does not create campaigns or write to app data."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from studio.library import FORMATS, HOOKS, plan, stories


def audit(start):
    rows = []
    previous = set()
    repeats = {}
    for i in range(180):
        day = str(start + timedelta(days=i))
        batch = plan(day, rows[-270:])
        assert len(batch) == len({p["format"] for p in batch}) == len({p["style"] for p in batch}) == 3
        assert not {r["plan"]["subject"] for r in rows[-21:]} & {p["subject"] for p in batch}
        for p in batch:
            assert not p["evidence"]
            assert all(t in p["caption"] for t in p["story"]["questions"])
            for key, value in [
                ("food", p["subject"]),
                ("pair", tuple(p["story"]["questions"])),
                ("hook", p["hook"]),
                ("hook_and_format", (p["hook"], p["format"])),
            ]:
                if (key, value) in previous:
                    repeats.setdefault(key, i + 1)
                previous.add((key, value))
            rows.append(dict(day=day, plan=p, code=p["code"], state="planned"))

    def window(days):
        items = [r["plan"] for r in rows[: days * 3]]
        return dict(
            slots=len(items),
            foods=len({p["subject"] for p in items}),
            question_pairs=len({tuple(p["story"]["questions"]) for p in items}),
            openings=len({p["hook"] for p in items}),
            styles=Counter(p["style"] for p in items),
            treatments=Counter(p["format"] for p in items),
        )

    assert len({r["code"] for r in rows}) == 540
    assert window(36)["question_pairs"] == 108
    return {
        "scope": "Forecast of the planning function only. The start is a test input. No real days elapsed, no metrics or posting were involved and no campaigns were created. Real observations can change the choices.",
        "start_input": str(start),
        "available_stories": len(list(stories())),
        "available_openings": len(list(stories())) * len(HOOKS),
        "formats": FORMATS,
        "first_repeat_day_within_180_days": repeats,
        "no_food_within_prior_seven_days": True,
        "windows_days": {str(n): window(n) for n in (9, 30, 36, 90, 180)},
        "limits": "Different questions still use the same food illustration. Fresh wording does not demonstrate incremental customer value.",
    }


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--start", type=date.fromisoformat, default=date(2026, 12, 15))
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    report = json.dumps(audit(args.start), indent=2)
    if args.out:
        args.out.write_text(report + "\n")
    print(report)
