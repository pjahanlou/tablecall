"""Package one rendered Pacific day for private review. Uses final audio and video files, never diner inputs."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import tempfile
from datetime import date, datetime
from pathlib import Path

from tablecall.store import SF, Store

from .film import levels, probe
from .instagram import Problem
from .narration import script
from .runtime import history, movie


def subtitles(plan):
    """Cues align to the six three-second voice slots. On-screen copy remains usable with audio off."""
    if plan.get("version", 1) < 2:
        raise Problem("No narration for this format")
    cues = ["WEBVTT\n"]
    for i, text in enumerate(script(plan)):
        cues.append(f"00:00:{i * 3:02}.000 --> 00:00:{(i + 1) * 3:02}.000\n{text}\n")
    return "\n".join(cues)


def package(store, day, dest):
    dest = Path(dest)
    if dest.exists():
        raise Problem("Choose a new export folder")
    rows = [r for r in history(store) if r["day"] == day]
    if len(rows) != 3 or len({r["checksum"] for r in rows}) != 3 or not all(r["checksum"] for r in rows):
        raise Problem("Three distinct finished encodes required")
    dest.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        staging = Path(tmp) / "pack"
        staging.mkdir(mode=0o700)
        for sub in ("Covers", "Captions"):
            (staging / sub).mkdir()
        films = []
        results = []
        for row in rows:
            plan = row["plan"]
            code = row["code"]
            src = movie(store, row)
            if not src.is_file():
                raise Problem("Export unavailable. Source film expired.")
            dst = staging / src.name
            shutil.copyfile(src, dst)
            sha = probe(dst)
            if sha != row["checksum"]:
                raise Problem("Film changed since rendering")
            volume, peak = levels(dst)
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-nostdin",
                    "-ss",
                    "1",
                    "-i",
                    str(dst),
                    "-frames:v",
                    "1",
                    "-q:v",
                    "2",
                    str(staging / "Covers" / (code + ".jpg")),
                ],
                check=True,
                timeout=30,
            )
            (staging / "Captions" / (code + ".vtt")).write_text(subtitles(plan))
            films.append({**plan, "sha256": sha})
            results.append(
                dict(
                    file=dst.name,
                    sha256=sha,
                    bytes=dst.stat().st_size,
                    LUFS=volume,
                    peak_dBTP=peak,
                    duration=18,
                    frames=540,
                    width=1080,
                    height=1920,
                    rate=30,
                    audio="AAC 48 kHz stereo",
                    video="H.264 yuv420p",
                    published=True
                    if row["state"] == "published"
                    else None
                    if row["state"] in ("sending", "checking")
                    else False,
                )
            )
        for title, report in (("drafts", films), ("media", results)):
            (staging / (title + ".json")).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        staging.rename(dest)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--day", type=date.fromisoformat, default=datetime.now(SF).date(), help="Pacific date, YYYY-MM-DD"
    )
    parser.add_argument("--out", required=True, type=Path, help="New folder for all three videos and captions")
    args = parser.parse_args()
    try:
        print(json.dumps(package(Store(), args.day.isoformat(), args.out), indent=2))
    except (Problem, OSError, ValueError, subprocess.SubprocessError) as exc:
        raise SystemExit(
            str(exc) if isinstance(exc, Problem) else "Export failed. Check media and destination."
        ) from None


if __name__ == "__main__":
    main()
