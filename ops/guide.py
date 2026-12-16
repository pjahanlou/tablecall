"""Export the public, device-only guide. No service credentials, numbers, or diner data."""

import json
from types import SimpleNamespace

from tablecall.questions import questions
from tablecall.store import ALLERGENS, PLACES, ROOT, TOPICS


def data():
    result = dict(
        places=[dict(id=k, **v, verified=None, available=None, dishes=[]) for k, v in PLACES.items()],
        allergens=ALLERGENS,
    )
    for scope in ["dish", "kitchen"]:
        result[scope] = questions(
            SimpleNamespace(dish="DISHNAME" if scope == "dish" else "", allergens=["ALLERGYLIST"], topics=TOPICS)
        )
    return result


if __name__ == "__main__":
    target = ROOT / "web" / "guide" / "directory.json"
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(data(), ensure_ascii=False))
