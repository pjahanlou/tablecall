"""Mix editorial voiceover only. Neither diner text nor restaurant replies can enter the narrator."""

import json
import subprocess
from functools import lru_cache

import numpy as np

from tablecall.store import ROOT

from .library import HOOKS, hook_for, stories, story

AUDIO = ROOT / "studio" / "art" / "narrator.opus"
INDEX = AUDIO.with_suffix(".json")
SAFETY = "Confirm with staff when you order."
ORDER = "Ask again at the table. Recipes can change."
PICK = "Pick the allergy."
DISH = "Name the dish."
CTA = "Build your question list with Tablecall."
CARD = "Show the kitchen your card."
CHOICES = "Keep your questions for the next place."
MORE = "Build a list for your next dinner."


def script(p):
    """Length is 18 seconds. Each line starts just after its matching cut."""
    s = story(p["subject"], p.get("edition", 0))
    action = {"card": CARD, "carry": CHOICES, "next": MORE}.get(p.get("action"), CTA)
    if p["format"] == "screen":
        return (p["hook"], PICK, DISH, s.first, s.second, action)
    reminder = ORDER if p["format"] == "ticket" else SAFETY
    return (p["hook"], s.reveal, s.first, s.second, reminder, action)


def phrases():
    return list(
        dict.fromkeys(
            [
                SAFETY,
                ORDER,
                PICK,
                DISH,
                CTA,
                CARD,
                CHOICES,
                MORE,
                *[
                    text
                    for _, _, s in stories()
                    for text in [s.first, s.second, s.reveal, *[hook_for(s, style) for style in HOOKS]]
                ],
            ]
        )
    )


@lru_cache(maxsize=1)
def index():
    return json.loads(INDEX.read_text())["phrases"]


def voiceover(plan, rate):
    if plan.get("version", 1) < 2:
        return None
    lines = script(plan)
    lookup = index()
    args = ["ffmpeg", "-v", "error", "-nostdin", "-filter_complex_threads", "1"]
    for line in lines:
        i = lookup[line]
        args.extend(["-ss", str(3 * i), "-t", "3", "-i", str(AUDIO)])
    args.extend(
        [
            "-filter_complex",
            "".join("[" + str(i) + ":a]" for i in range(6)) + "concat=n=6:v=0:a=1",
            "-ar",
            str(rate),
            "-ac",
            "1",
            "-f",
            "f32le",
            "pipe:1",
        ]
    )
    pcm = subprocess.check_output(args, timeout=20)
    speech = np.frombuffer(pcm, dtype="<f4")
    if len(speech) != 18 * rate or not np.all(np.isfinite(speech)):
        raise ValueError("Invalid narration bank")
    for line in speech.reshape((6, 3 * rate)):
        if np.max(np.abs(line)) < 0.1:
            raise ValueError("Missing narration")
    return speech
