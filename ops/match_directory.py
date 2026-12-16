"""Check SF permit identity and last historical inspection in two pinned DPH source tables.

Never import phone numbers, use a permit as permission, or present a rating as allergy evidence.
"""

import csv
import hashlib
import sys
from collections import Counter
from pathlib import Path

from tablecall.store import PLACES

REF = "84472df219dd0744ed921e9e4f17a58d43aa47ee"
BUSINESS_SHA = "521163dba42c74ce9d4dfae5a673ddc9f1ce48b691d63f966038ac06fb04f284"
INSPECTION_SHA = "1a5667a78e2ce9e271fd426f3baff7b31ab35318f650a148e123c34fe37ec6d7"
AS_OF = "2026-12-15"


def norm(street):
    return " ".join(street.lower().split()).removesuffix(" bldg")


def read(path, sha):
    if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
        raise ValueError("Unexpected snapshot hash. Review the source before refreshing.")
    with path.open() as f:
        yield from csv.DictReader(f)


def verify(businesses, inspections):
    lookup = {row["business_id"]: row for row in read(businesses, BUSINESS_SHA)}
    latest = {}
    for row in read(inspections, INSPECTION_SHA):
        when = row["inspection_date"]
        k = row["business_id"]
        if when and when <= AS_OF:
            latest[k] = max(latest.get(k, ""), when)
    if len(PLACES) != 100 or any(
        len({norm(p[key]) for p in PLACES.values()}) != 100 for key in ("record", "street", "name")
    ):
        raise ValueError("Expected 100 distinct permits, names and addresses")
    counts = Counter()
    for p in PLACES.values():
        k = p["record"]
        row = lookup[k]
        area = p["area"].removesuffix(" District")
        if (
            row["analysis_neighborhood"] != area
            or row["business_name"] != p["dba"]
            or not row["business_city"].upper().startswith("SAN FRANCISCO")
            or norm(row["business_address"]) != norm(p["street"])
            or "RESTAURANT" not in row["permit_type"]
            or latest[k] != p["inspected"]
            or not ("2025-01-01" <= p["inspected"] <= AS_OF)
        ):
            raise ValueError(p["name"] + " / " + row["business_address"])
        counts[area] += 1
    if counts != Counter({a: 25 for a in ("Mission", "North Beach", "Inner Sunset", "Marina")}):
        raise ValueError("Expected 25 listings in each area")
    print(counts)
    print("Latest dated records", Counter(p["inspected"][:4] for p in PLACES.values()))


if __name__ == "__main__":
    verify(Path(sys.argv[1]), Path(sys.argv[2]))
