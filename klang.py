"""Eigene Sounds rechnen, damit sie frei verwendbar sind: python klang.py   -> sounds/eigen-*.wav"""
import wave
from pathlib import Path
import numpy as np

SR, R = 48000, np.random.default_rng(7)


def t_(d):
    return np.arange(int(d * SR)) / SR


def band(d, lo, hi):                             # gefiltertes Rauschen
    n = int(d * SR)
    f, X = np.fft.rfftfreq(n, 1 / SR), np.fft.rfft(R.standard_normal(n))
    x = np.fft.irfft(X * np.clip((f - lo) / (lo * .5 + 1), 0, 1) * np.exp(-(f / hi) ** 2), n)
    return x / np.abs(x).max()


def tone(f, t):                                  # f darf sich ueber die Zeit aendern
    return np.sin(2 * np.pi * np.cumsum(np.broadcast_to(f, t.shape)) / SR)


def beep(f):
    t = t_(.13)
    return (np.sign(tone(f, t)) * .35 + tone(f, t) * .65) * np.minimum(1, np.minimum(t / .004, (t[-1] - t) / .02))


def slam():                                      # schwerer Aufprall: Bass, Knall, Geklapper
    t = t_(1.0)
    x = 1.5 * tone(34 + 75 * np.exp(-t * 16), t) * np.exp(-t * 5) + .8 * band(1.0, 60, 2600) * np.exp(-t * 20)
    for d in (.09, .16, .22, .3, .36, .45):
        k = int(d * SR)
        x[k:] += .28 * (1 - d) * band(1.0, 500, 5200)[:len(t) - k] * np.exp(-t[:len(t) - k] * 45)
    return np.tanh(1.7 * x)


def crash():                                     # Boden bricht: tiefer Schlag, Bretter, Schutt
    t = t_(1.5)
    x = 1.6 * tone(30 + 60 * np.exp(-t * 9), t) * np.exp(-t * 3.2) + 1.1 * band(1.5, 90, 4200) * np.exp(-t * 8)
    for d in np.sort(R.uniform(.02, 1.0, 34)):
        k, r = int(d * SR), R.uniform(25, 90)
        x[k:] += R.uniform(.2, .6) * (1 - .7 * d) * band(1.5, R.uniform(200, 900), R.uniform(1500, 6500))[:len(t) - k] * np.exp(-t[:len(t) - k] * r)
    return np.tanh(1.5 * x)


def creak():                                     # Holz aechzt, immer hoeher gespannt
    t = t_(.9)
    f = 24 + 46 * (t / .9) ** 2 + 5 * np.sin(23 * t)
    saw = (np.cumsum(f) / SR) % 1
    return np.convolve(np.exp(-saw * 22) - .1, np.sin(2 * np.pi * 640 * t_(.012)) * np.exp(-t_(.012) * 260), "same") * np.minimum(1, t / .1) * np.minimum(1, (.9 - t) / .05)


def fall(d=5.2):                                 # Fahrtwind
    t = t_(d)
    return band(d, 180, 900) * (.75 + .25 * np.sin(2 * np.pi * .9 * t)) + .35 * band(d, 900, 3600) * (.6 + .4 * np.sin(2 * np.pi * 1.7 * t))


def lava(d=2.0):
    t = t_(d)
    return band(d, 25, 130) * np.minimum(1, np.minimum(t / .25, (d - t) / .2))


def space(d=5.5):                                # weicher Klangteppich
    t = t_(d)
    return sum(a * tone(f, t) * (.7 + .3 * np.sin(2 * np.pi * r * t + f)) for f, a, r in
               ((110, 1, .2), (164.8, .7, .27), (220, .5, .33), (277.2, .4, .4), (415.3, .18, .5))) * np.minimum(1, np.minimum(t / .5, (d - t) / .2))


def bell():                                      # Waage zufrieden
    t = t_(1.1)
    x = np.zeros_like(t)
    for d, f in ((0, 1318.5), (.11, 1760)):
        k = int(d * SR)
        u = t[:len(t) - k]
        x[k:] += (tone(f, u) + .35 * tone(2.76 * f, u) * np.exp(-u * 9)) * np.exp(-u * 5) * np.minimum(1, u / .003)
    return x


def tink():                                      # kleine Erde stoesst an
    t = t_(.5)
    return sum(a * tone(f, t) for f, a in ((2093, 1), (3520, .5), (5900, .25))) * np.exp(-t * 13) * np.minimum(1, t / .002)


def lift():                                      # Fahrstuhlmusik: leiser Bossa
    b, x = .27, np.zeros(int(5.6 * SR))

    def note(at, f, d, a, bass=False):
        t = t_(d)
        y = (tone(f, t) + .3 * tone(2 * f, t) * np.exp(-t * 6) + (0 if bass else .12 * tone(4 * f, t) * np.exp(-t * 14))) * np.exp(-t * (3 if bass else 3.6)) * np.minimum(1, np.minimum(t / .006, (d - t) / .03))
        k = int(at * SR)
        y = y[:max(0, len(x) - k)]
        x[k:k + len(y)] += a * y
    f = lambda m: 440 * 2 ** ((m - 69) / 12)
    for bar, (root, ch) in enumerate((((48, (64, 67, 71, 74))), (45, (64, 67, 72, 76)), (50, (65, 69, 72, 76)), (43, (65, 69, 71, 76)), (48, (64, 67, 71, 74)))):
        o = bar * 4 * b
        for p, m in ((0, root), (1.5, root + 7), (2, root + 7), (3.5, root)):
            note(o + p * b, f(m), .5, .5, True)
        for p in (0, 1, 2.5):
            for m in ch:
                note(o + p * b, f(m), .42, .13)
        for p, m in zip((.5, 1.5, 2, 3), ((79, 76, 74, 71), (76, 79, 84, 79), (81, 77, 76, 72), (74, 77, 79, 83), (84, 83, 79, 76))[bar]):
            note(o + p * b, f(m), .6, .3)
    for k in range(int(5.5 / b * 2)):                # Shaker
        n = band(.05, 5000, 14000) * np.exp(-t_(.05) * 70)
        p = int(k * b / 2 * SR)
        x[p:p + len(n)] += (.07 if k % 2 else .12) * n[:len(x) - p]
    return x


def whoosh(d=.32, lo=350, hi=2600):               # Pfote schneidet durch die Luft
    t = t_(d)
    u = t / d
    return (band(d, lo, hi) * np.exp(-((u - .62) / .2) ** 2) + .5 * band(d, hi, hi * 3) * np.exp(-((u - .7) / .12) ** 2))


def punch(f=150, d=.5):                          # Treffer: Knall, Klatschen, kurzer Bass
    t = t_(d)
    x = 1.3 * tone(48 + f * np.exp(-t * 38), t) * np.exp(-t * 11) + 1.2 * band(d, 300, 4200) * np.exp(-t * 42)
    k = int(.011 * SR)
    x[k:] += .7 * band(d, 1200, 9000)[:-k] * np.exp(-t[:-k] * 65)
    return np.tanh(2.4 * x)


def impact(d=1.5):                               # Impact Frame: schwerer Schlag mit Nachhall
    t = t_(d)
    x = 1.7 * tone(30 + 130 * np.exp(-t * 13), t) * np.exp(-t * 3.1) + 1.4 * band(d, 120, 5200) * np.exp(-t * 17)
    x += .5 * band(d, 90, 900) * np.exp(-t * 4) + .22 * sum(tone(q, t) for q in (523, 787, 1187)) * np.exp(-t * 6)
    return np.tanh(2.2 * x)


def sog(d=.8):                                   # Luft wird eingesogen, kurz vor dem Schlag
    t = t_(d)
    u = t / d
    return band(d, 400, 5200) * u ** 4 * np.minimum(1, (1 - u) * 40) + .5 * tone(90 + 500 * u ** 3, t) * u ** 3 * np.minimum(1, (1 - u) * 40)


def aura(d=2.2):                                 # Energie laedt sich auf
    t = t_(d)
    w = .6 + .4 * np.sign(np.sin(2 * np.pi * 15 * t))
    return (.8 * band(d, 90, 700) * w + .3 * band(d, 1500, 6000) * w ** 2 + .6 * tone(55 + 50 * t / d, t) + .2 * tone(220 + 240 * (t / d) ** 2, t)) * np.minimum(1, np.minimum(t / .15, (d - t) / .05))


def fuellen(d=.75):                              # Lebensbalken laeuft voll
    t = t_(d)
    return np.sign(tone(440 * 2 ** (np.floor(t / d * 14) / 7), t)) * .5 * np.minimum(1, (d - t) / .03) * (.55 + .45 * np.sign(np.sin(2 * np.pi * 20 * t)))


def kampfmusik(d=9.6, bpm=150):                  # Automatenmusik: Saegezahn-Bass, Riff, Schlagzeug
    b, x = 60 / bpm, np.zeros(int((d + 1) * SR))
    f = lambda m: 440 * 2 ** ((m - 69) / 12)

    def dazu(at, y, a):
        k = int(at * SR)
        y = y[:max(0, len(x) - k)]
        x[k:k + len(y)] += a * y

    def saw(m, l, c=9):
        t = t_(l)
        return sum(tone(f(m) * n * (1 + .0015 * n % 2), t) / n for n in range(1, c)) * np.exp(-t * 3.5) * np.minimum(1, np.minimum(t / .004, (l - t) / .012))
    kick = lambda: tone(45 + 130 * np.exp(-t_(.25) * 32), t_(.25)) * np.exp(-t_(.25) * 13)
    snare = lambda: band(.2, 700, 7000) * np.exp(-t_(.2) * 22) + .6 * tone(190, t_(.2)) * np.exp(-t_(.2) * 28)
    hat = lambda: band(.05, 6000, 15000) * np.exp(-t_(.05) * 75)
    riff = (0, 0, 12, 0, 0, 10, 0, 7, 0, 0, 12, 0, 3, 5, 6, 7)
    mel = (76, None, 79, 76, 81, None, 79, 76, 74, 76, None, 71, 74, None, 76, None)
    for k in range(int(d / b * 4)):
        bar, s = k // 16, k % 16
        root = (40, 40, 36, 38)[bar % 4]
        at = k * b / 4
        dazu(at, saw(root + riff[s] * (1 if s % 2 == 0 or s > 11 else 0), b / 4 * .95), .30)
        if s % 4 == 0 or s in (7, 10):
            dazu(at, kick(), .8)
        if s % 8 == 4:
            dazu(at, snare(), .5)
        if s % 2 == 0:
            dazu(at, hat(), .16)
        if s in (0, 6):
            for q in (12, 19, 24):
                dazu(at, saw(root + q, b * .9, 6), .11)
        if mel[s]:
            dazu(at, np.sign(tone(f(mel[s] + (0, 0, -4, -2)[bar % 4]), t_(b / 4 * 1.6))) * np.exp(-t_(b / 4 * 1.6) * 7), .11)
    return np.tanh(1.3 * x[:int(d * SR)])


if __name__ == "__main__":
    out = Path(__file__).parent / "sounds"
    for name, x in dict(slam=slam(), crash=crash(), creak=creak(), fall=fall(), lava=lava(), space=space(), bell=bell(), tink=tink(), lift=lift(), whoosh=whoosh(), punch1=punch(), punch2=punch(110), punch3=punch(200), impact=impact(), sog=sog(), aura=aura(), fuellen=fuellen(),
                        kampf=kampfmusik(),
                        beep1=beep(880), beep2=beep(1108.7), beep3=beep(1396.9), error=np.r_[beep(440), np.zeros(2400), beep(440), np.zeros(2400), beep(440)]).items():
        x = x / np.abs(x).max() * .8
        with wave.open(str(out / f"eigen-{name}.wav"), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
            w.writeframes((x * 32767).astype("<i2").tobytes())
        print(f"eigen-{name}", f"{len(x) / SR:.2f} s")
