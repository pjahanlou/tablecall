"""Release engineering test. A compressed calendar in an isolated non-publishing container."""

import argparse
import datetime as dt
import hashlib
import json
import os
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx


def run(full_library=False):
    if not __debug__:
        raise RuntimeError("Please enable assertions")
    if any(os.getenv(s) != "no" for s in ("CALLS_ENABLED", "PUBLISH_ENABLED", "STUDIO_ENABLED")):
        raise RuntimeError("Turn off external services and use an isolated container")
    if set(os.listdir("/sys/class/net")) != {"lo"}:
        raise RuntimeError("Only run inside a container with --network none")
    assert not any(
        os.getenv(s)
        for s in ("PUBLIC_ORIGIN", "IG_USER_ID", "TWILIO_AUTH_TOKEN", "IG_ACCESS_TOKEN", "RENDER_EXTERNAL_URL")
    )
    if os.environ.get("DATA_DIR") != "/data/state" or Path("/data/state").exists():
        raise RuntimeError("Use only a fresh container with no data volume")
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    os.environ["OMP_NUM_THREADS"] = "1"
    from studio.film import levels
    from studio.library import story
    from studio.runtime import exclusive, history, movie, prepare
    from tablecall.store import Store

    store = Store()
    finished = threading.Event()
    usage = []
    durations = []
    errors = []

    def report_progress(*items):
        print(*items, file=sys.stderr, flush=True)

    def monitor():
        with httpx.Client(base_url="http://127.0.0.1:3000", timeout=5, trust_env=False) as client:
            while not finished.is_set():
                rss = 0
                for path in Path("/proc").glob("[0-9]*/status"):
                    try:
                        rss += sum(
                            int(line.split()[1])
                            for line in path.read_text().splitlines()
                            if line.startswith("VmRSS:")
                        )
                    except OSError:
                        pass
                usage.append(rss)
                try:
                    t = time.monotonic()
                    h = client.get("/health")
                    b = client.get("/api/bootstrap")
                    latency = (time.monotonic() - t) * 1000
                    assert h.json() == {"worker": True, "places": 100}
                    payload = b.json()
                    assert len(payload["places"]) == 100 and not any(r["available"] for r in payload["places"])
                    durations.append(latency)
                except Exception as ex:
                    errors.append(type(ex).__name__)
                finished.wait(0.95)

    web = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "tablecall.app:create_app",
            "--factory",
            "--no-access-log",
            "--log-level",
            "error",
            "--host",
            "127.0.0.1",
            "--port",
            "3000",
        ]
    )
    try:
        for _ in range(70):
            try:
                if httpx.get("http://127.0.0.1:3000/health", timeout=2, trust_env=False).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            if web.poll() is not None:
                raise ValueError("web process failed")
            finished.wait(0.2)
        else:
            raise ValueError("web startup timeout")
        m = threading.Thread(target=monitor)
        m.start()
        tests = []
        with exclusive(store):
            for i in range(36 if full_library else 9):
                day = (dt.date(2026, 12, 16) + dt.timedelta(days=i)).isoformat()
                start = time.monotonic()
                prepare(store, day)
                elapsed = round(time.monotonic() - start, 2)
                results = []
                for row in history(store):
                    if row["day"] != day:
                        continue
                    path = movie(store, row)
                    sha = hashlib.sha256(path.read_bytes()).hexdigest()
                    assert (
                        sha == row["checksum"]
                        and row["state"] == "ready"
                        and row["metrics"] is None
                        and row["events"] is None
                    )
                    lufs, peak = levels(path)
                    plan = row["plan"]
                    current = story(plan["subject"], plan.get("edition", 0))
                    assert all(q in plan["caption"] for q in (current.first, current.second))
                    results.append(
                        dict(
                            subject=current.food,
                            edition=plan.get("edition", 0),
                            allergy=current.avoid,
                            hook=plan["hook"],
                            style=plan["style"],
                            format=plan["format"],
                            questions=[current.first, current.second],
                            bytes=path.stat().st_size,
                            LUFS=lufs,
                            peak_dBTP=peak,
                            sha256=sha,
                        )
                    )
                assert len({r["format"] for r in results}) == 3
                tests.append(dict(batch_index=i + 1, production_seconds=elapsed, files=results))
                report_progress(
                    i + 1,
                    "batches complete",
                    elapsed,
                    "seconds",
                    max(usage or [0]),
                    "KiB sampled RSS",
                    len(durations),
                    "probes",
                    len(errors),
                    "faults",
                )
    finally:
        finished.set()
        if "m" in locals():
            m.join(timeout=12)
        web.terminate()
        web.wait(timeout=12)
    allfiles = [p for t in tests for p in t["files"]]
    expected = 108 if full_library else 27
    assert len({p["subject"] for p in allfiles}) == 27
    assert len(allfiles) == len({p["sha256"] for p in allfiles}) == expected
    assert len({p["hook"] for p in allfiles}) == expected
    assert len({tuple(p["questions"]) for p in allfiles}) == expected
    assert len({(p["subject"], p["allergy"]) for p in allfiles}) == expected
    output = {
        "scope": f"Isolated accelerated QA on a single allowed logical CPU, with web service active and container networking disabled. {len(tests)} batches rendered consecutively. No time-based publishing, external calls, Instagram traffic or customer activity. No enforced memory limit.",
        "completed_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "files": len(allfiles),
        "distinct_subjects": len(set(f["subject"] for f in allfiles)),
        "distinct_hooks": len({p["hook"] for p in allfiles}),
        "distinct_question_pairs": len({tuple(p["questions"]) for p in allfiles}),
        "max_batch_seconds": max(x["production_seconds"] for x in tests),
        "combined_bytes": sum(x["bytes"] for x in allfiles),
        "peak_sampled_process_RSS_KiB": max(usage),
        "checks": "Each encode passed full decode and stream checks on creation. Separate HTTP probes read health and 100 directory entries under load.",
        "pairs_of_local_probes": len(durations),
        "failed_pairs": len(errors),
        "p95_pair_ms": round(statistics.quantiles(durations, n=20)[18], 2),
        "batches": tests,
    }
    print(json.dumps(output, indent=2))
    assert not errors and len(durations) > 0


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument(
        "--full-library", action="store_true", help="Render all 108 story variations on a test volume"
    )
    run(args.parse_args().full_library)
