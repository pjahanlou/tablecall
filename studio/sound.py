"""Original stereo mini-scores. Tuned FM keys, syncopated bass, pitched percussion and cue sounds."""

import hashlib
import wave

import numpy as np

from .narration import voiceover

RATE = 48000
TAU = 2 * np.pi


def make_score(plan, path):
    seconds = plan["seconds"]
    seed = int(hashlib.sha256(plan["code"].encode()).hexdigest()[:8], 16)
    rng = np.random.default_rng(seed)
    mode = ["field", "ticket", "screen", "counter", "pantry"].index(plan["format"])
    # All the cuts sit on three-second boundaries.
    beat = [0.5, 0.6, 0.375, 0.75, 3 / 7][mode]
    transpose = seed % 5 - 2
    out = np.zeros((int(seconds * RATE), 2), dtype=np.float32)

    def add(at, signal, vol, pan=0.5):
        i = int(at * RATE)
        n = min(len(signal), len(out) - i)
        if n <= 0:
            return
        out[i : i + n] += vol * signal[:n, None] * np.sqrt([1 - pan, pan])

    def axis(d):
        return np.arange(int(RATE * d), dtype=np.float32) / RATE

    def tone(at, note, d, vol, voice="keys", pan=0.5):
        t = axis(d)
        f = 440 * 2 ** ((note + transpose - 69) / 12)
        ph = TAU * f * t
        if voice == "keys":
            sig = (
                np.sin(ph + (0.7 + mode * 0.6) * np.sin(2 * ph + 0.002 * ph) * np.exp(-t * 10))
                + 0.24 * np.sin(ph * 2.005)
                + 0.16 * np.sin(ph * 0.996)
            )
            decay = 2.7
        elif voice == "bass":
            sig = np.tanh(1.45 * (np.sin(ph + 0.23 * np.sin(ph)) + 0.14 * np.sin(ph * 2.01)))
            decay = 1.9
        elif voice == "mallet":
            sig = np.sin(ph) + 0.21 * np.sin(ph * 2.01) + 0.3 * np.sin(ph * 3.995) * np.exp(-18 * t)
            decay = 5.5
        else:
            sig = np.sin(ph) * (0.64 + 0.36 * np.sin(16 * TAU * t)) + 0.4 * np.sin(ph * 1.41)
            decay = 7
        env = np.minimum(t * 280, 1) * np.exp(-decay * t) * np.minimum((d - t) * 18, 1)
        add(at, sig * env, vol, pan)

    def kick(at, vol):
        t = axis(0.44)
        add(at, np.sin(TAU * (51 * t + 2.7 * (1 - np.exp(-t * 45)))) * np.exp(-t * 13), vol)

    def hat(at, vol, wide=False):
        t = axis(0.24)
        noise = rng.normal(0, 0.35, len(t) + 1)
        add(at, np.diff(noise) * np.exp(-t * (25 if wide else 64)), vol, rng.uniform(0.2, 0.8))

    def clap(at):
        t = axis(0.16)
        for i in range(3):
            n = np.convolve(rng.normal(0, 0.82, len(t)), np.ones(6) / 6, mode="same")
            add(
                at + i * 0.009,
                (n + 0.15 * np.sin(t * TAU * 215)) * np.exp(-t * (22 + i * 18)),
                0.28,
                0.2 + 0.3 * i,
            )

    chords = [
        [(38, 53, 57, 60, 64), (43, 53, 59, 62, 64), (36, 52, 55, 59, 62), (41, 52, 57, 60, 64)],
        [(41, 57, 60, 64, 67), (40, 55, 59, 62, 67), (38, 53, 57, 60, 64), (43, 55, 59, 62, 65)],
        [(36, 55, 59, 62, 64), (33, 55, 60, 64, 67), (38, 57, 60, 64, 65), (43, 53, 59, 62, 64)],
        [(45, 55, 59, 60, 64), (38, 54, 57, 60, 64), (43, 54, 57, 59, 62), (40, 55, 59, 62, 66)],
        [(39, 55, 58, 62, 65), (36, 51, 55, 58, 62), (41, 56, 60, 63, 67), (34, 53, 56, 60, 62)],
    ][mode]
    for bar in range(int(seconds / (4 * beat)) + 1):
        root, *chord = chords[bar % 4]
        anchor = bar * 4 * beat
        for pulse in [0, 1.5, 2.75] if mode != 2 else [0, 2.5]:
            for j, note in enumerate(chord):
                tone(
                    anchor + (pulse * beat) + j * 0.012,
                    note,
                    beat * (2 if pulse == 0 else 0.84),
                    0.085,
                    "mallet" if mode == 3 else "keys",
                    0.21 + 0.18 * j,
                )
        for pulse, n in [(0, root), (1.54, root + 12), (2.45, root + 7), (3.48, root + 12)]:
            tone(anchor + pulse * beat, n, beat * 0.91, 0.33 if not pulse else 0.205, "bass")
        if bar != 3:
            for pulse in [[0, 1.5, 2, 3.52], [0, 1.72, 2.56], [0, 2, 2.52], [0, 1.65, 2.5], [0, 1.52, 2.52, 3.54]][
                mode
            ]:
                kick(anchor + pulse * beat, 0.51 if pulse == 0 else 0.33)
            for pulse in [1, 3]:
                clap(anchor + pulse * beat + 0.012)
            for j in range(8):
                hat(anchor + (j * 0.5 + (j % 2) * 0.045) * beat, 0.105 if j % 2 else 0.05, j == 7)
        if bar % 2 == 0:
            for j, pulse in enumerate([0.5, 1, 1.55, 2.55, 3.05]):
                n = chord[(j + mode + seed) % 4] + 12
                tone(anchor + beat * pulse, n, 0.42, 0.105, "mallet", 0.38 + 0.12 * (j % 3))
    for i, at in enumerate([0, 3, 6, 9, 12, 15]):
        if at:
            t = axis(0.19)
            swoosh = np.convolve(rng.normal(0, 0.5, len(t)), np.ones(16) / 16, mode="same")
            add(at - 0.17, swoosh * np.sin(t * np.pi / 0.19) ** 1.5, 0.45, 0.7)
        if mode == 1:
            for j in range(6):
                hat(at + j * 0.036, 0.14)
                tone(at + j * 0.036, 72 + j % 2, 0.065, 0.07, "mallet")
        if mode == 4 and i < 5:
            # A metal knock and a pull-tab pop align with the illustrations.
            t = axis(0.29)
            knock = sum(np.sin(TAU * 525 * t * f) / f for f in (1, 2.16, 3.42, 4.66))
            add(at + 0.25, knock * np.exp(-19 * t) * np.minimum(1, t * 400), 0.17, 0.38)
            if i in (1, 4):
                release = np.sin(TAU * (117 * t + 6 * (1 - np.exp(-30 * t))))
                add(at + 0.52, release * np.exp(-27 * t), 0.32, 0.62)
                hat(at + 0.53, 0.2, wide=True)
        if mode == 3 and i < 5:
            # Two short, inharmonic ceramic taps as the place setting arrives.
            t = axis(0.31)
            for delay, pitch, pan in ((0.2, 961, 0.3), (0.32, 1318, 0.7)):
                ping = sum(np.sin(TAU * pitch * t * f) / f for f in (1, 1.47, 2.15))
                add(at + delay, ping * np.exp(-t * 16) * np.minimum(1, t * 1200), 0.136, pan)
        if i == 0 or i == 5:
            for j, n in enumerate([76, 79]):
                tone(at + 0.14 * j, n, 0.45, 0.14, "ring" if i == 0 else "mallet")
        elif mode == 2:
            tone(at + 0.25, 79, 0.22, 0.14, "mallet")
    # Short stereo room tails, gentle limiting and click-free ends.
    out[7400:] += out[:-7400, ::-1] * 0.09
    out[1210:] += out[:-1210, ::-1] * 0.06
    out = np.tanh(out * 1.75)
    out[:480] *= np.linspace(0, 1, 480)[:, None]
    out[-12000:] *= np.linspace(1, 0, 12000)[:, None]
    out *= 0.84 / max(abs(out).max(), 0.01)
    speech = voiceover(plan, RATE)
    if speech is not None:
        # A quiet instrumental bed rises in the gaps. Keep the words in the center
        # and duck in advance so a transient never hides the start of a question.
        power = np.sqrt(np.mean(speech.reshape(-1, RATE // 100) ** 2, axis=1))
        activity = np.minimum(np.convolve(power, np.ones(19) / 0.55, mode="same"), 1)
        gain = 0.46 - 0.28 * np.convolve(activity, np.ones(15) / 15, mode="same")
        out *= np.repeat(gain.astype(np.float32), RATE // 100)[:, None]
        out += speech[:, None] * 1.36
        out = np.tanh(out) * 0.94
    data = (out * 32767).astype("<i2")
    with wave.open(str(path), "wb") as f:
        f.setparams((2, 2, RATE, 0, "NONE", "NONE"))
        f.writeframes(data.tobytes())
