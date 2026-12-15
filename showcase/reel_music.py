"""Render "On the label", a 96 bpm instrumental for DistillDesk's voice-SOP film.

Only NumPy and the standard library are used. Each pair of 4/4 bars is five
seconds. Rhythm thins for the quote and returns for the walkthrough.
"""
from pathlib import Path
import wave

import numpy as np

RATE = 48_000
BEAT = 60 / 96
TAU = np.pi * 2
DEST = Path(__file__).resolve().parents[1] / "dist/reel10/music.wav"

# Root and four keys. The upper voices move mostly in steps.
HARMONY = {
    "F": (41, 57, 60, 64, 67),   # Fmaj9
    "E": (40, 55, 59, 62, 67),   # Em7
    "D": (38, 53, 57, 60, 64),   # Dm9
    "G": (43, 53, 59, 62, 64),   # G13
    "A": (45, 55, 60, 64, 67),   # Am7
    "B": (35, 55, 59, 62, 64),   # G6/B
    "C": (36, 55, 59, 62, 64),   # Cmaj9
    "S": (43, 53, 57, 60, 62),   # G9sus
    "T": (36, 55, 60, 64, 69),   # C6
}
# Two-bar phrases: chords, beat strength, and a quiet plucked response.
PAIRS = [
    ("FS", 0, [(0, 67), (.75, 64), (1.5, 69), (3, 67), (5.5, 62), (6.5, 65)]),
    ("CE", .83, [(.5, 67), (2, 64), (3.5, 62), (5, 59), (6.5, 62)]),
    ("FG", .90, [(0, 64), (1.5, 69), (2.5, 67), (4.5, 62), (6, 64), (7.5, 67)]),
    ("AD", .65, [(0, 69), (1, 67), (2.75, 64), (5.5, 65), (6.5, 64)]),
    ("EF", .35, [(1.5, 62), (3, 59), (4.5, 60), (6.5, 64)]),
    ("DS", .66, [(.75, 65), (2.5, 69), (5, 62), (5.75, 65), (7, 67)]),
    ("CB", .88, [(0, 67), (.75, 64), (1.5, 69), (3, 67), (5.5, 62), (7, 59)]),
    ("AF", .93, [(.5, 60), (2.5, 64), (3.5, 67), (4.5, 69), (6, 72), (7.5, 69)]),
    ("DG", 1, [(0, 65), (1.5, 64), (3, 62), (4.5, 59), (6, 62), (6.5, 64)]),
    ("EA", .92, [(.5, 67), (2.5, 71), (3.5, 67), (4.5, 64), (6.5, 60)]),
    ("FS", .87, [(0, 64), (.75, 60), (1.5, 65), (3, 64), (4.5, 62), (6, 65), (7, 67)]),
    ("CT", 0, [(0, 67), (.75, 64), (1.5, 69), (3, 67), (4, 60)]),
]


def synthesize():
    mix = np.zeros((RATE * 60, 2))
    send = np.zeros_like(mix)
    rng = np.random.default_rng(731)

    def place(beat, samples, gain, pan=0, echo=0):
        start = round(beat * BEAT * RATE)
        end = min(len(mix), start + len(samples))
        signal = samples[:end-start, None] * gain * np.sqrt([1 - pan, 1 + pan])
        mix[start:end] += signal
        if echo:
            send[start:end] += signal * echo

    def note(at, pitch, duration, timbre, level, pan):
        t = np.arange(round(RATE * duration)) / RATE
        angle = TAU * 440 * 2 ** ((pitch - 69) / 12) * t
        if timbre == "keys":
            # A slowly beating tine with a short, damped attack.
            x = np.sin(angle + .36 * np.sin(2 * angle) * np.exp(-11 * t))
            x += .35 * np.sin(angle * 1.0032) + .15 * np.sin(angle * 2) * np.exp(-3*t)
            attack, decay, wet = .022, 1.22, .55
        elif timbre == "string":
            x = np.sin(angle) + .32 * np.sin(2.001 * angle) * np.exp(-4*t)
            x += .18 * np.sin(3.004 * angle) * np.exp(-8*t)
            x += .09 * np.sin(4.002 * angle) * np.exp(-13*t)
            attack, decay, wet = .005, 2.87, 1
        else:
            x = np.sin(angle) + .39 * np.sin(2*angle) + .16 * np.sin(3*angle) * np.exp(-3*t)
            attack, decay, wet = .013, 1.45, 0
        env = (1 - np.exp(-t/attack)) * np.exp(-t*decay)
        env *= np.clip((duration-t)/.082, 0, 1)**2
        place(at, x * env, level * rng.uniform(.965, 1.035), pan, wet)

    d = np.arange(round(.46 * RATE)) / RATE
    thump = np.sin(TAU * (57*d + 1.8 * (1 - np.exp(-48*d))))
    thump *= (1 - np.exp(-990*d)) * np.exp(-13*d)
    wood = (np.sin(TAU*392*d) + .5*np.sin(TAU*640*d) + .18*np.sin(TAU*1324*d))
    wood *= (1 - np.exp(-1000*d)) * np.exp(-37*d)

    def brush(at, strength, pan, length):
        # A soft band of noise, avoiding bright sibilance under the narration.
        raw = rng.normal(size=len(d))
        smooth = np.convolve(raw, np.hanning(17)/4, "same")
        noise = smooth - np.convolve(smooth, np.hanning(51)/25, "same")
        place(at, noise * (1-np.exp(-435*d)) * np.exp(-length*d), strength, pan, .18)

    for k, (chords, rhythm, melody) in enumerate(PAIRS):
        for offset, pitch in melody:
            emphasis = .11 if k in (0, 11) else .076
            note(k*8 + offset, pitch, 1.8, "string", emphasis, .15)
        for j, symbol in enumerate(chords):
            root, *keys = HARMONY[symbol]
            base = k*8 + j*4
            for i, pitch in enumerate(keys):
                note(base + i*.021, pitch, 2.43, "keys", .047, -.57 + i*.36)
            note(base + .034, root, 1.14 if rhythm else 2.25, "bass", .126, 0)
            if not rhythm:
                continue
            if k != 4:
                for i in (1, 3):
                    note(base + 1.55 + i*.014, keys[i], .48, "keys", .031*rhythm, -.23)
                note(base + 2.55, root + (12 if j else 7), .55, "bass", .092*rhythm, 0)
                if j and k not in (3, 5, 10):
                    next_root = HARMONY[PAIRS[k+1][0][0]][0]
                    note(base + 3.56, next_root+2, .22, "bass", .07*rhythm, 0)
            place(base, thump, .205*rhythm)
            if k != 4:
                place(base+(2.55 if j else 2), thump, .137*rhythm)
            for beat in (1, 3):
                brush(base+beat+.014, .062*rhythm, -.18, 20)
                place(base+beat+.018, wood, .058*rhythm, -.22, .35)
            for beat in range(4):
                brush(base+beat+rng.uniform(.531, .557), .036*rhythm, .27, 38)
            if j and k in (2, 5, 8):
                place(base + 3.765, wood, .029, .32, .52)

    for delay, level in ((.028, .15), (.049, .12), (.089, .08), (.117, .05),
                         (BEAT*.75, .195), (BEAT*1.50, .091), (BEAT*2.25, .038)):
        n = round(delay * RATE)
        mix[n:] += level * send[:-n, ::-1]
    mix[-RATE*2:] *= np.linspace(1, 0, RATE*2)[:, None]**2
    return mix * (.62 / np.max(np.abs(mix)))


if __name__ == "__main__":
    pcm = np.rint(synthesize() * 32767).astype("<i2")
    DEST.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(DEST), "wb") as handle:
        handle.setparams((2, 2, RATE, 0, "NONE", "NONE"))
        handle.writeframes(pcm.tobytes())
    print(DEST)
