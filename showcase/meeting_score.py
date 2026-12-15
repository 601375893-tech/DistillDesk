"""One Brief, Three Answers · original 120 BPM instrumental, no samples.

Each two-second measure follows the cut. The opening four-note motif returns
in different registers for the three modules, then resolves in the outro.
"""
from pathlib import Path
import wave

import numpy as np


OUT = Path(__file__).resolve().parents[1] / "dist/meeting/music.wav"
RATE = 48000
BEAT = 60 / 120
TAU = 2 * np.pi

# Bass and gently moving upper voices in B-flat major.
CHORD = {
    "B": (34, 53, 58, 62, 65),
    "T": (34, 53, 60, 62, 67),
    "D": (38, 53, 57, 60, 65),
    "E": (39, 55, 58, 62, 65),
    "F": (41, 53, 57, 60, 67),
    "S": (41, 55, 58, 60, 65),
    "C": (36, 55, 58, 62, 63),
    "G": (43, 53, 58, 62, 65),
    "A": (33, 53, 57, 60, 65),
    "R": (34, 55, 58, 62, 65),
}
# Harmony, rhythmic weight, plucked line (beat, MIDI).
MOTIF = ((0, 62), (.75, 65), (1.5, 72), (2.5, 70))
BARS = [
    # Question and product introduction.
    ("E", 0, MOTIF), ("S", 0, ((.5, 67), (2, 65))),
    ("T", .46, ((0, 62), (1.5, 65), (3, 60))), ("D", .66, ((.5, 57), (2.5, 60))),
    # Knowledge: spare, alternating pluck and piano.
    ("E", .76, MOTIF), ("B", .63, ((.5, 65), (2, 62))),
    ("G", .62, ((1, 58), (1.75, 62), (3, 65))),
    ("D", .48, ((.5, 60), (2.5, 57))),
    ("C", .53, ((.5, 63), (2, 67), (3.5, 62))),
    ("E", .67, ((.5, 58), (1.5, 62), (2.5, 65))),
    ("S", .45, ((0, 67), (2, 65))),
    # Project: syncopation and a lower, inverted answer.
    ("T", .96, MOTIF), ("A", .88, ((.5, 69), (2, 65), (3, 60))),
    ("G", .92, ((.5, 62), (2.5, 58), (3, 60))),
    ("E", .94, ((0, 62), (1.5, 67), (2.25, 65), (3, 62))),
    ("C", .89, ((1, 63), (2.5, 60))),
    ("D", .88, ((.5, 57), (1.5, 60), (2, 62))),
    ("S", .6, ((0, 65), (1.75, 67))),
    # Enterprise: half-time wood taps and longer notes.
    ("G", .74, ((0, 62), (.75, 65), (1.5, 70), (2.5, 67))),
    ("D", .65, ((.5, 65), (2, 60))),
    ("E", .71, ((1, 62), (2.5, 58))),
    ("B", .67, ((.75, 65), (2, 62))),
    ("C", .75, ((.5, 60), (1.5, 63), (2.75, 67))),
    ("E", .81, ((.5, 65), (2, 62), (3, 58))),
    ("F", .76, ((0, 60), (1.5, 65), (3.5, 69))),
    # Three parallel outputs and the closing signature.
    ("G", .97, ((0, 70), (1.5, 65), (2.5, 62))),
    ("E", 1, ((0, 67), (1.5, 62), (2.5, 58))),
    ("S", .77, ((0, 60), (.75, 65), (1.5, 67), (2.5, 65))),
    ("T", 0, MOTIF), ("R", 0, ((0, 58), (.09, 65))),
]


def render():
    assert len(BARS) * 4 * BEAT == 60
    audio = np.zeros((60 * RATE, 2))
    room = np.zeros_like(audio)
    rng = np.random.default_rng(1842)

    def add(beat, src, vol, pan=0, wet=0):
        start = round(RATE * BEAT * beat)
        end = min(start + len(src), len(audio))
        stereo = src[:end-start, None] * vol * np.sqrt([1-pan, 1+pan])
        audio[start:end] += stereo
        if wet:
            room[start:end] += stereo * wet

    def play(beat, pitch, duration, style, vol, pan=0):
        t = np.arange(round(duration * RATE)) / RATE
        a = 440 * TAU * 2 ** ((pitch-69)/12) * t
        if style == "piano":
            x = .65*np.sin(a) + .35*np.sin(a*1.003)
            x += .28*np.sin(2.0008*a)*np.exp(-3.3*t) + .12*np.sin(3.003*a)*np.exp(-5*t)
            attack, decay, wet = .013, 1.25, .72
        elif style == "pluck":
            x = np.sin(a+.31*np.sin(a)*np.exp(-11*t))
            x += .15*np.sin(3.002*a)*np.exp(-5*t) + .05*np.sin(5*a)*np.exp(-19*t)
            attack, decay, wet = .0045, 3.65, .94
        elif style == "halo":
            x = np.sin(.997*a) + .75*np.sin(1.002*a)
            attack, decay, wet = .28, .65, .5
        else:
            x = np.sin(a)+.33*np.sin(2*a)+.12*np.sin(3*a)*np.exp(-6*t)
            attack, decay, wet = .011, 1.88, 0
        env = -np.expm1(-t/attack) * np.exp(-decay*t)
        tail = .52 if style=="halo" else .09
        env *= np.clip((duration-t)/tail, 0, 1)**2
        add(beat, x*env, vol*rng.uniform(.96, 1.04), pan, wet)

    t = np.arange(round(RATE*.4))/RATE
    kick = np.sin(TAU*(54*t+1.75*(1-np.exp(-51*t))))
    kick *= -np.expm1(-710*t)*np.exp(-14*t)
    stick = np.sin(TAU*326*t)+.5*np.sin(TAU*520*t)+.26*np.sin(TAU*830*t)
    stick *= -np.expm1(-1300*t)*np.exp(-43*t)

    def shake(beat, vol, pan, decay):
        noise = rng.normal(size=len(t))
        low = np.convolve(noise, np.hanning(17)/4, mode="same")
        band = low - np.convolve(low, np.hanning(41)/20, mode="same")
        add(beat, band * -np.expm1(-431*t)*np.exp(-decay*t), vol, pan, .15)

    for n,(name,weight,notes) in enumerate(BARS):
        at = n*4
        bass,*keys = CHORD[name]
        downbeat = n in (0, 2, 4, 11, 18, 25, 28, 29)
        for j,pitch in enumerate(keys):
            play(at+.024*j, pitch, 2.36, "piano", .059 if downbeat else .047, -.52+j*.35)
            if j in (0,2) and (n<2 or n>=18):
                play(at+.05*j, pitch, 2.5, "halo", .020, -.62 if j else .62)
        for k,(off,note) in enumerate(notes):
            gain = .112 if downbeat else .075
            play(at+off, note, 1.68, "pluck", gain if k==0 else gain*.86, .23 if k%2 else -.14)
        play(at+.025, bass, 1.81 if not weight else 1.2, "bass", .132 if n else .089)
        if not weight:
            continue
        if n not in (10,17,24,27):
            play(at+2.53, bass+12, .46, "bass", .091*weight)
            for j in (0,2):
                play(at+1.53+.016*j, keys[j], .64, "piano", .035*weight, .3 if j else -.3)
        add(at, kick, .194*weight)
        if n in (11,13,15,18,25,26):
            add(at+1.51, kick, .12*weight)
        if n not in (2,7,10,17,24,27):
            add(at+(2.5 if n%2 else 2), kick, .158*weight)
        for beat in ((2,) if 18<=n<25 else (1,3)):
            add(at+beat+.025, stick, .061*weight, -.2, .24)
            shake(at+beat+.016, .070*weight, -.24, 19)
        for beat in range(4):
            shake(at+beat+rng.uniform(.507,.534), .038*weight, .34, 36)
        if n in (3,10,17,24,27):
            add(at+3.53, stick, .038, .29, .4)

    for delay,amount in ((.031,.125),(.046,.104),(.094,.071),(.144,.052),
                         (.375,.168),(.75,.078),(1.125,.045),(1.5,.018)):
        count = round(delay*RATE)
        audio[count:] += room[:-count,::-1]*amount
    audio[-RATE:] *= np.cos(np.linspace(0,np.pi/2,RATE))[:,None]**2
    return audio * (.64/np.max(np.abs(audio)))


if __name__=="__main__":
    samples = np.rint(render()*32767).astype("<i2")
    OUT.parent.mkdir(exist_ok=True, parents=True)
    with wave.open(str(OUT),"wb") as f:
        f.setparams((2,2,RATE,0,"NONE","NONE"))
        f.writeframes(samples.tobytes())
    print(OUT)
