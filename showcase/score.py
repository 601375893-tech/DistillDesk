"""Render the original DistillDesk theme "Marginalia" with NumPy, without samples.

From the repository root run python3 showcase/score.py. At 96 BPM, two
bars are exactly five seconds, so the phrase boundaries match the edit.
"""
from pathlib import Path
import wave

import numpy as np

RATE = 48_000
BEAT = 60 / 96
OUTPUT = Path(__file__).resolve().parents[1] / "dist/showcase/score.wav"
TAU = 2 * np.pi

# Bass note and open voicing in MIDI pitches, D major.
CHORDS = {
    "D": (38, 57, 62, 66, 76), "F": (42, 57, 62, 64, 69),
    "G": (43, 54, 59, 62, 69), "A": (45, 55, 59, 61, 64),
    "B": (35, 54, 57, 62, 73), "E": (40, 55, 59, 62, 66),
    "S": (45, 55, 57, 62, 64), "T": (38, 54, 57, 62, 69),
}
# The four-note turn returns in different octaves over a changing left hand.
PHRASES = [
    ("DG", [(0, 69), (.52, 74), (1.5, 76), (2, 78), (3.5, 76), (4, 74), (6, 71)]),
    ("FA", [(.5, 69), (1, 73), (1.75, 74), (3, 69), (4.5, 71), (5, 73), (6.5, 64)]),
    ("BG", [(0, 66), (1.5, 69), (2, 74), (2.5, 73), (4, 71), (5, 66), (7, 69)]),
    ("DE", [(0, 74), (1, 76), (1.5, 78), (2.5, 76), (4, 71), (5.5, 74), (6, 76)]),
    ("GA", [(.5, 78), (1.5, 79), (2, 78), (3.5, 74), (4, 76), (6, 73), (7.5, 69)]),
    ("BF", [(0, 71), (1.5, 66), (3, 62), (4.5, 64), (6, 69)]),
    ("ES", [(.5, 67), (1.5, 71), (3, 74), (4, 69), (5.5, 71), (6.5, 73), (7, 76)]),
    ("DG", [(0, 78), (.5, 81), (1.5, 76), (2, 78), (3.5, 76), (4, 74), (6, 71), (7.5, 74)]),
    ("FA", [(0, 76), (1.5, 73), (2.5, 69), (3, 66), (4, 64), (5.5, 69), (6, 73)]),
    ("BG", [(0, 74), (.5, 76), (1, 78), (2.5, 81), (4, 79), (5, 78), (6.5, 74)]),
    ("ES", [(0, 71), (1.5, 74), (2, 66), (3.5, 67), (4, 69), (5, 71), (6.5, 73)]),
    ("DT", [(0, 69), (.5, 74), (1.5, 76), (2, 78), (3.5, 76), (4, 74)]),
]


def render():
    rng = np.random.default_rng(179)
    mix = np.zeros((60 * RATE, 2))
    room = np.zeros_like(mix)

    def put(beat, signal, level, pan=0, wet=0):
        start = round(beat * BEAT * RATE)
        chunk = mix[start:start + len(signal)]
        stereo = signal[:len(chunk), None] * level * np.sqrt([1 - pan, 1 + pan])
        chunk += stereo
        if wet:
            room[start:start + len(chunk)] += wet * stereo

    def play(when, pitch, kind, gain, pan=0, length=1):
        t = np.arange(round(RATE * length)) / RATE
        w = TAU * 440 * 2 ** ((pitch - 69) / 12) * t
        if kind == "key":
            sound = (.64 * np.sin(w) + .36 * np.sin(w * 1.0025)
                     + .24 * np.sin(w * 2.002) * np.exp(-3 * t)
                     + .15 * np.sin(w * 3.009) * np.exp(-8 * t))
            attack, decay, wet = .017, 1.65, .6
        elif kind == "mallet":
            sound = (np.sin(w + .28 * np.sin(w * 2) * np.exp(-22 * t))
                     + .27 * np.sin(2.006 * w) * np.exp(-5 * t)
                     + .19 * np.sin(3.97 * w) * np.exp(-18 * t))
            attack, decay, wet = .004, 3.5, 1
        else:
            sound = np.sin(w) + .25 * np.sin(w * 2) + .07 * np.sin(w * 3)
            attack, decay, wet = .015, 1.4, 0
        envelope = (1 - np.exp(-t / attack)) * np.exp(-t * decay)
        envelope *= np.clip((length - t) / .095, 0, 1) ** 2
        put(when, sound * envelope, gain * rng.uniform(.94, 1.05), pan, wet)

    drum_time = np.arange(int(.45 * RATE)) / RATE
    kick = np.sin(TAU * (52 * drum_time + 2.4 * (1 - np.exp(-44 * drum_time))))
    kick *= (1 - np.exp(-900 * drum_time)) * np.exp(-14 * drum_time)

    def brush(beat, level, rim):
        noise = rng.standard_normal(len(drum_time))
        if rim:
            taps = np.convolve(noise, np.ones(12) / 5, "same")
            taps += .46 * np.sin(TAU * 328 * drum_time)
        else:
            taps = np.diff(noise, prepend=0) * .5
        env = (1 - np.exp(-770 * drum_time)) * np.exp((-23 if rim else -41) * drum_time)
        put(beat, taps * env, level, -.22 if rim else .33, .25)

    for n, (pair, theme) in enumerate(PHRASES):
        for offset, note in theme:
            play(n * 8 + offset, note, "mallet", .135 if offset % 1 else .17,
                 .12, 2.4 if n == 11 else 1.5)
        for j, chord in enumerate(pair):
            base = n * 8 + 4 * j
            root, *voicing = CHORDS[chord]
            last = n == 11 and j == 1
            for i, note in enumerate(voicing):
                play(base + i * .023, note, "key", .078, -.45 + .23 * i, 2.48)
                if 0 < n < 11 and n != 5 and i in (1, 2):
                    play(base + (2.52 if j else 1.52) + .015 * i, note, "key", .043, -.28, .69)
            play(base, root, "bass", .128 if last else .167, length=2.35 if last else 1.15)
            if n in (0, 5, 11):
                continue
            play(base + 2.52, root + (7 if j == 0 else 12), "bass", .093, length=.54)
            put(base, kick, .224)
            if n != 6 or j:
                put(base + (2.5 if n in (2, 7, 9) else 2), kick, .144)
            for k in (1, 3):
                brush(base + k + .013, .068, True)
            for k in range(4):
                brush(base + k + rng.uniform(.511, .542), .026 if k % 2 else .036, False)
            if n in (3, 4, 7, 8, 9):
                for k in (1.78, 3.27):
                    brush(base + k, .017, False)
                for i, note in enumerate(voicing[1:]):
                    play(base + .53 + i, note + 12, "mallet", .029, -.5, .6)

    # Early reflections and a quiet dotted-eighth stereo echo.
    for delay, level in ((.033, .12), (.056, .085), (.081, .063), (.13, .05),
                         (.75 * BEAT, .128), (1.5 * BEAT, .061), (2.25 * BEAT, .032)):
        samples = round(delay * RATE)
        mix[samples:] += room[:-samples, ::-1] * level
    mix[-RATE:] *= np.linspace(1, 0, RATE)[:, None] ** 2
    return np.tanh(mix * 1.58) * .90


if __name__ == "__main__":
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    pcm = np.rint(render() * 32767).astype("<i2")
    with wave.open(str(OUTPUT), "wb") as wav:
        wav.setparams((2, 2, RATE, 0, "NONE", "NONE"))
        wav.writeframes(pcm.tobytes())
    print(OUTPUT)
