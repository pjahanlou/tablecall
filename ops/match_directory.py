"""Check historical identity and neighborhood against the cited public DPH snapshot. Never imports numbers."""

import csv
import hashlib
import sys
from collections import Counter
from pathlib import Path

from tablecall.store import PLACES


def norm(text):
    return " ".join(text.lower().split())


def verify(snapshot):
    if (
        hashlib.sha256(snapshot.read_bytes()).hexdigest()
        != "79b3d09e3c697820400088aea8b79205a65e4359b39b3518f38fb473ccb49e8c"
    ):
        raise ValueError("Unexpected snapshot hash. Review source before refreshing.")
    with snapshot.open() as file:
        index = {(v["permit_number"], v["inspection_date"], v["dba"]): v for v in csv.DictReader(file)}
    if len(PLACES) != 100 or len({p["record"] for p in PLACES.values()}) != 100:
        raise ValueError("Expected 100 distinct permits")
    counts = Counter()
    for p in PLACES.values():
        row = index[p["record"], p["inspected"], p["dba"]]
        area = p["area"].removesuffix(" District")
        if (
            row["analysis_neighborhood"] != area
            or p["inspected"] > "2026-09-22"
            or not norm(row["street_address"]).startswith(norm(p["street"]))
        ):
            raise ValueError(p["name"] + " / " + row["street_address"])
        counts[area] += 1
    print(counts)


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
