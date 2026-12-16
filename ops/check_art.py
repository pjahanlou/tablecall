"""Exercise every story, hook and treatment. This checks layout bounds, never creative performance."""

import argparse
import itertools
import json
from pathlib import Path
from unittest.mock import patch

from studio import film, library, narration, typeset


def check():
    if set(narration.phrases()) != set(narration.index()):
        raise ValueError("Refresh the editorial audio")
    text_positions = 0
    smallest = 1000
    outside = set()
    original = typeset.label

    def tracked(im, txt, x, y, size, color, face="bold", align="center"):
        nonlocal text_positions, smallest
        text_positions += 1
        w, h = typeset.lettering(txt, face, size, color).size
        if x - w / 2 < 60 or x + w / 2 > 960 or y - h / 2 < 180 or y + h / 2 > 1540:
            outside.add((txt, round(x - w / 2), round(x + w / 2), round(y - h / 2), round(y + h / 2)))
        smallest = min(smallest, size)
        return original(im, txt, x, y, size, color, face, align)

    frames = scripts = 0
    with patch.object(typeset, "label", tracked), patch.object(film, "label", tracked):
        for (subject, edition, s), style, fmt in itertools.product(
            library.stories(), library.HOOKS, library.FORMATS
        ):
            p = dict(
                subject=subject,
                edition=edition,
                format=fmt,
                style=style,
                hook=library.hook_for(s, style),
                code=library.key_code("2026-12-16", 0, subject),
                seconds=18,
                version=3,
            )
            if not all(line in narration.index() for line in narration.script(p)):
                raise ValueError(f"Missing narration for {p['code']}")
            scripts += 1
            # Wording of the remaining scenes is independent of the opening style.
            for i in range(6 if style == library.HOOKS[0] else 1):
                film.frame(p, i * 3 + 1.92)
                frames += 1
                if i == 5:
                    for action in ["next", "carry", "card"]:
                        film.frame({**p, "action": action}, 17.5)
                        frames += 1
            typeset.lettering.cache_clear()
    return {
        "variations": scripts,
        "sampled_frames": frames,
        "text_placements": text_positions,
        "min_type_px": smallest,
        "issues": sorted(outside),
        "scope": "Title and caption bounding boxes within the designed margins at the sampled frames. Excludes artwork inside screenshots and platform overlays.",
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    result = check()
    report = json.dumps(result, indent=2)
    print(report)
    if args.out:
        args.out.write_text(report + "\n")
    if result["issues"]:
        raise SystemExit(1)
