"""One-time content preparation. Keep weights and optional voice-building packages off the production host.

Run only after changing editorial material. Outputs speech samples, never a voice model or speaker identity.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from studio.narration import AUDIO, INDEX, phrases

HZ = 24000
MODEL = "kokoro-v1.0.onnx"
VOICES = "voices-v1.0.bin"
SOURCE = "https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.1"
HASHES = {
    MODEL: "beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a",
    VOICES: "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}
VOICE = "af_heart"


def pronunciation(phones):
    # Kokoro's English tokens use Y for the diphthong in soy, oil and oyster.
    # Passing two separate phones can turn "soy" into "sigh" in this voice.
    return phones.replace("ɔɪ", "Y").replace("kwˈɑːsɑ̃s", "kɹəsˈɑnts").replace("kwˈɑːsɑ̃", "kɹəsˈɑnt")


def speaker(directory):
    import onnxruntime as ort
    from kokoro_onnx import Kokoro

    for name, sha in HASHES.items():
        with (directory / name).open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != sha:
                raise ValueError("Unexpected voice asset")
    ort.disable_telemetry_events()
    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 3
    opt.inter_op_num_threads = 1
    session = ort.InferenceSession(str(directory / MODEL), sess_options=opt, providers=["CPUExecutionProvider"])
    model = Kokoro.from_session(session, str(directory / VOICES))

    def render(text, speed):
        # This release uses float32 speed while older exported copies expect integers.
        ph = pronunciation(model.tokenizer.phonemize(text, "en-us"))
        tokens = model.tokenizer.tokenize(ph)
        style = model.get_voice_style(VOICE)[len(tokens)]
        samples = session.run(
            None,
            {
                "input_ids": np.array([[0, *tokens, 0]], dtype=np.int64),
                "speed": np.asarray([speed], dtype=np.float32),
                "style": np.asarray(style, dtype=np.float32),
            },
        )[0].reshape(-1)
        peak = np.max(np.abs(samples))
        active = np.flatnonzero(np.abs(samples) > peak * 0.004)
        return samples[max(0, active[0] - 670) : active[-1] + 1800]

    return render


def voice_line(render, line, cache):
    text = re.sub(r"\b[Pp]ho\b", "Fuh", line.replace("Tablecall", "Table Call"))
    text = text.replace("Focaccia", "Fo kah cha").replace("focaccia", "fo kah cha")
    text = text.replace("’", "'").replace("Crème brûlée", "Crem broo lay").replace("crème brûlée", "crem broo lay")
    bank = "v3" if re.search(r"oi|oy|croissant|\bpho\b", line, re.I) else "v2"
    key = hashlib.sha256((bank + VOICE + text).encode()).hexdigest()
    ready = cache / (key + ".npy")
    if ready.exists():
        return np.load(ready, allow_pickle=False)
    speed = 1.035
    v = render(text, speed)
    if len(v) > 2.71 * HZ:
        speed = min(1.23, speed * len(v) / (2.62 * HZ))
        v = render(text, speed)
    if len(v) > 2.74 * HZ:
        factor = len(v) / (2.68 * HZ)
        if factor > 1.14:
            print("REVISE", repr(line), len(v) / HZ, flush=True)
            return
        v = np.frombuffer(
            subprocess.check_output(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-ar",
                    str(HZ),
                    "-ac",
                    "1",
                    "-f",
                    "f32le",
                    "-i",
                    "pipe:0",
                    "-af",
                    f"atempo={factor}",
                    "-f",
                    "f32le",
                    "pipe:1",
                ],
                input=v.tobytes(),
            ),
            dtype=np.float32,
        )
    if not 0.5 * HZ < len(v) < 2.79 * HZ or not np.all(np.isfinite(v)):
        raise ValueError(f"Verify timing for {line}")
    v = v / np.sqrt(np.mean(v * v)) * 0.15
    v = np.tanh(v * 1.23) * 0.90
    v[:180] *= np.linspace(0, 1, 180)
    v[-430:] *= np.linspace(1, 0, 430)
    samples = np.zeros(3 * HZ, dtype=np.float32)
    offset = int(0.09 * HZ)
    samples[offset : offset + len(v)] = v
    np.save(ready, samples)
    return samples


def make(directory):
    cache = directory / "editorial"
    cache.mkdir(exist_ok=True)
    render = speaker(directory)
    lines = phrases()
    missing = False
    with tempfile.TemporaryDirectory(dir=AUDIO.parent) as tmp:
        raw = Path(tmp) / "voice.f32"
        opus = Path(tmp) / "narrator.opus"
        with raw.open("wb") as f:
            for i, line in enumerate(lines):
                samples = voice_line(render, line, cache)
                if samples is None:
                    missing = True
                else:
                    f.write(samples.astype("<f4").tobytes())
                if i % 10 == 0:
                    print("Processed", i + 1, "of", len(lines), flush=True)
        if missing:
            raise ValueError("Shorten long lines and rerun")
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "f32le",
                "-ar",
                str(HZ),
                "-ac",
                "1",
                "-i",
                str(raw),
                "-c:a",
                "libopus",
                "-b:a",
                "64k",
                "-application",
                "audio",
                "-map_metadata",
                "-1",
                str(opus),
            ],
            check=True,
        )
        os.replace(opus, AUDIO)
    INDEX.write_text(
        json.dumps(
            {
                "source": SOURCE,
                "voice": VOICE,
                "model": "Kokoro v1.0, Apache-2.0",
                "license": "Original Tablecall scripts, synthetic speech. No recorded customer or staff speech.",
                "sha256": hashlib.sha256(AUDIO.read_bytes()).hexdigest(),
                "phrases": {line: i for i, line in enumerate(lines)},
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n"
    )
    print("Prepared", len(lines), "cues")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path, help="Directory with the verified Kokoro model and voices")
    make(p.parse_args().directory)
