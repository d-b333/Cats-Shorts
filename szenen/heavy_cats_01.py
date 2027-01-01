"""Heavy Cats 01: eine Katze, die immer schwerer wird. Waage -> freier Fall -> Weltall.
VFX_SRC enthaelt: xa (Bilder 40-107, Faktor 4), xb (Bilder 156-179, Faktor 6), aa und ab (Masken dazu), bg (Hintergruende)."""
import functools, os
import cv2, numpy as np
from vfx import *

D = os.environ["VFX_SRC"]
LED, LEDOK = (40, 50, 255), (110, 255, 90)
rnd = np.random.default_rng(5)


# ---------- Bausteine ----------
SEG = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abcdfg"}


def digit(a, ch, x, y, w, h, th):                # Siebensegment
    g = 5
    P = dict(a=((x + g, y), (x + w - g, y)), b=((x + w, y + g), (x + w, y + h / 2 - g)), c=((x + w, y + h / 2 + g), (x + w, y + h - g)),
             d=((x + g, y + h), (x + w - g, y + h)), e=((x, y + h / 2 + g), (x, y + h - g)), f=((x, y + g), (x, y + h / 2 - g)), g=((x + g, y + h / 2), (x + w - g, y + h / 2)))
    for s, (p, q) in P.items():
        p, q = np.array(p), np.array(q)
        d = (q - p) / np.linalg.norm(q - p)
        n = np.array([-d[1], d[0]]) * th / 2
        p, q = p + d * 2, q - d * 2
        poly = np.array([p, p + d * th / 2 + n, q - d * th / 2 + n, q, q - d * th / 2 - n, p + d * th / 2 - n])
        cv2.fillConvexPoly(a, np.round(poly * 16).astype(np.int32), 255 if s in SEG.get(ch, "") else 20, cv2.LINE_AA, 4)


@functools.lru_cache(60)
def display(text, unit="kg", color=LED, small=None, size=0):
    """Anzeige der Waage als (Bild, Deckung): Ziffern mit Siebensegment, Woerter in Leuchtschrift"""
    w, h = 940, 300
    im = np.zeros((h + 40, w + 40, 3), np.float32)
    al = np.zeros((h + 40, w + 40), np.uint8)

    def box(m, x0, y0, x1, y1, r, v):
        cv2.rectangle(m, (x0 + r, y0), (x1 - r, y1), v, -1, cv2.LINE_AA), cv2.rectangle(m, (x0, y0 + r), (x1, y1 - r), v, -1, cv2.LINE_AA)
        for c in ((x0 + r, y0 + r), (x1 - r, y0 + r), (x0 + r, y1 - r), (x1 - r, y1 - r)):
            cv2.circle(m, c, r, v, -1, cv2.LINE_AA)
    box(al, 20, 20, 20 + w, 20 + h, 38, 255)
    yy = np.linspace(0, 1, h + 40)[:, None, None]
    im[:] = np.array((214, 220, 224)) * (1.05 - .3 * yy)                # Gehaeuse wie die echte Waage
    inner = np.zeros_like(al)
    box(inner, 44, 44, w - 4, h - 4, 20, 255)
    im = mix(im, (14, 12, 16), inner.astype(np.float32) / 255)
    a = np.zeros((h + 40, w + 40), np.float32)
    if all(c in "0123456789.," for c in text):
        m = np.zeros((h + 40, w + 40), np.uint8)
        x = w - 200 - sum(36 if c in ".," else 132 for c in text)
        for c in text:
            if c in ".,":
                cv2.circle(m, (int(x) - 2, 238), 11, 255, -1, cv2.LINE_AA)
                x += 36
            else:
                digit(m, c, x + 14, 92, 88, 148, 23)
                x += 132
        a = m.astype(np.float32) / 255
        u = label(unit, 120, (255, 255, 255))[1]
        y0, x0 = 170 - u.shape[0] // 2 + 22, w - 190
        a[y0:y0 + u.shape[0], x0:x0 + u.shape[1]] = np.maximum(a[y0:y0 + u.shape[0], x0:x0 + u.shape[1]], u[:, :a.shape[1] - x0])
    else:
        rows = text.split("|")
        for k, r in enumerate(rows):
            s = size or 128
            u = label(r, s, (255, 255, 255))[1]
            y0, x0 = int((h + 40) / 2 + (k - (len(rows) - 1) / 2) * s * 1.05 - u.shape[0] / 2), (w + 40 - u.shape[1]) // 2
            a[y0:y0 + u.shape[0], x0:x0 + u.shape[1]] = np.maximum(a[y0:y0 + u.shape[0], x0:x0 + u.shape[1]], u)
    im = im + np.array(color, np.float32) * (blur(a, 16) * .8 + blur(a, 5) * .35)[..., None] * (inner > 0)[..., None]
    im = mix(im, np.array(color) * .8 + 50, a)
    gl = np.zeros_like(al)
    cv2.fillConvexPoly(gl, np.array([(44, 44), (360, 44), (200, h - 4), (44, h - 4)]), 255)
    im = im + 11 * ((gl > 0) & (inner > 0))[..., None]
    return np.clip(im, 0, 255).astype(np.float32), al.astype(np.float32) / 255


class Cat:
    """Freigestellte Katze samt Schale aus Zwischenbildern"""
    def __init__(s, rgb, alpha, first, k):
        s.c, s.a = Frames(f"{D}/{rgb}", first, k), Frames(f"{D}/{alpha}", first, k)

    @functools.lru_cache(4)
    def get(s, pos):
        im, a = s.c(pos).astype(np.float32), s.a(pos)[..., 0].astype(np.float32) / 255
        return im, np.clip((a - .22) / .7, 0, 1)                          # Rand leicht einziehen: kein heller Saum


def paste(im, cat, cx, cy, scale, rot=0., pivot=(545, 560), tint=None, rim=None, wob=0., t=0.):
    """Katze einsetzen. wob = Fahrtwind, der Fell und Backen flattern laesst. rim = Lichtsaum (Farbe, Richtung)."""
    rgb, a = cat
    M = cv2.getRotationMatrix2D(pivot, rot, scale)
    M[:, 2] += cx - pivot[0], cy - pivot[1]
    if wob:
        I = cv2.invertAffineTransform(M)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        X, Y = I[0, 0] * xx + I[0, 1] * yy + I[0, 2], I[1, 0] * xx + I[1, 1] * yy + I[1, 2]
        q = np.clip((620 - Y) / 500, 0, 1)                                # Schale bleibt starr
        X += wob * q * np.sin(Y / 34 - t * 42) * (.6 + .4 * np.sin(X / 90))
        Y += wob * .9 * q * np.sin(X / 52 + t * 33)
        X, Y = X.astype(np.float32), Y.astype(np.float32)
        A = cv2.remap(a, X, Y, cv2.INTER_LINEAR)
        C = cv2.remap(rgb, X, Y, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    else:
        A = cv2.warpAffine(a, M, (W, H), flags=cv2.INTER_LINEAR)
        C = cv2.warpAffine(rgb, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    if tint is not None:
        C = C * np.asarray(tint, np.float32)
    if rim is not None:                                                   # Licht der Umgebung auf der Kante
        col, (dx, dy), s = rim
        e = np.clip(A - cv2.warpAffine(blur(A, 14), np.float32([[1, 0, -dx], [0, 1, -dy]]), (W, H)), 0, 1)
        C = C + np.array(col, np.float32) * (e * s)[..., None]
    A = A[..., None]
    return im * (1 - A) + np.clip(C, 0, 255) * A


def bg(name, w=W):
    im = cv2.imread(f"{D}/bg/{name}.png")
    return cv2.resize(im, (w, round(im.shape[0] * w / im.shape[1])), interpolation=cv2.INTER_LANCZOS4).astype(np.float32)


class Debris:
    """Brocken und Staub nach einem Durchbruch"""
    def __init__(s, x, y, n, colors, up=900, seed=1, spread=520, tropfen=False):
        s.tropfen = tropfen
        r = np.random.default_rng(seed)
        s.p = np.c_[x + r.normal(0, spread * .45, n), y + r.normal(0, 30, n)]
        s.v = np.c_[r.normal(0, spread, n), -r.uniform(.1, 1, n) * up]
        s.r, s.w, s.a = r.uniform(10, 74, n) * r.uniform(.45, 1, n), r.uniform(-9, 9, n), r.uniform(0, 6, n)
        s.c = [np.array(colors[i], np.float32) * f for i, f in zip(r.integers(0, len(colors), n), r.uniform(.6, 1.15, n))]
        s.s = [np.c_[np.cos(w := np.sort(r.uniform(0, 2 * np.pi, 6))), np.sin(w)] * r.uniform(.55, 1, (6, 1)) for _ in range(n)]
        s.d = np.c_[r.normal(0, spread * .6, 26), r.uniform(-260, 90, 26), r.uniform(90, 230, 26)]
        s.x, s.y = x, y

    def draw(s, im, t, scroll=0., dust=(176, 190, 200), amount=1.):
        if t < 0 or t > 1.6:
            return im
        fog = np.zeros((H // 8 + 1, W // 8 + 1), np.float32)
        for dx, dy, r in s.d:
            g = ease(t * 2.2)
            cv2.circle(fog, (int((s.x + dx * (.5 + g)) / 8), int((s.y + dy * g + scroll) / 8)), int(r * (.5 + 1.1 * g) / 8), float(.5 * max(0, 1 - t / 1.1)), -1)
        fog = cv2.resize(cv2.GaussianBlur(fog, (0, 0), 9), (W, H)) * amount
        im = mix(im, dust, np.clip(fog, 0, .92))
        glut = np.zeros((H, W), np.float32)
        for (x, y), (vx, vy), r, w, a, c, q in zip(s.p, s.v, s.r, s.w, s.a, s.c, s.s):
            px, py = x + vx * t, y + vy * t + 1100 * t * t + scroll
            if -60 < py < H + 60:
                R = np.array([[np.cos(a + w * t), -np.sin(a + w * t)], [np.sin(a + w * t), np.cos(a + w * t)]])
                if s.tropfen:                                             # gluehende Tropfen, in Flugrichtung gestreckt
                    b, g = .3 * r * max(.3, 1 - t), np.degrees(np.arctan2(vy + 2200 * t, vx))
                    cv2.ellipse(glut, (int(px * 8), int(py * 8)), (int(b * 17), int(b * 6)), g, 0, 360, 1., -1, cv2.LINE_AA, 3)
                    continue
                poly = np.round((q * r @ R + (px, py)) * 8).astype(np.int32)
                cv2.fillConvexPoly(im, poly, c.tolist(), cv2.LINE_AA, 3)
                cv2.fillConvexPoly(im, np.round((q * r * .55 @ R + (px - r * .15, py - r * .2)) * 8).astype(np.int32), (c * 1.25).tolist(), cv2.LINE_AA, 3)
        if s.tropfen:
            g = np.clip(glut, 0, 1)
            im = np.clip(im + np.array((20, 95, 255), np.float32) * (blur(g, 22) * 2.2)[..., None], 0, 255)
            im = mix(im, (130, 228, 255), g)
        return im


def katzenform(n=1000):
    """Dicke Katze als Umriss, sofort erkennbar: runder Bauch, Kopf mit Ohren, Schwanz"""
    a = np.zeros((n, n), np.uint8)
    e = lambda x, y, p, q, w=0: cv2.ellipse(a, (x, y), (p, q), w, 0, 360, 255, -1, cv2.LINE_AA)
    e(470, 660, 360, 300), e(470, 300, 215, 180)
    for m in (-1, 1):
        cv2.fillConvexPoly(a, np.int32([(470 + m * 205, 290), (470 + m * 190, 40), (470 + m * 50, 150)]), 255, cv2.LINE_AA)
        e(470 + m * 170, 930, 110, 50)
    cv2.polylines(a, [np.int32([(760, 840), (870, 800), (925, 700), (905, 590), (930, 510)])], False, 255, 78, cv2.LINE_AA)
    e(930, 510, 39, 39)
    return cv2.GaussianBlur(a, (0, 0), 7)


def kurve(t, keys):
    """Weiche, monotone Kurve durch Stuetzpunkte [(Zeit, Wert)]"""
    x, y = np.array(keys, float).T
    d = np.diff(y) / np.diff(x)
    m = np.r_[d[0], [0 if a * b <= 0 else 2 * a * b / (a + b) for a, b in zip(d, d[1:])], d[-1]]
    t = float(np.clip(t, x[0], x[-1]))
    i = min(len(d) - 1, int(np.searchsorted(x, t, "right")) - 1)
    h, u = x[i + 1] - x[i], (t - x[i]) / (x[i + 1] - x[i])
    return (2 * u ** 3 - 3 * u ** 2 + 1) * y[i] + (u ** 3 - 2 * u ** 2 + u) * h * m[i] + (3 * u ** 2 - 2 * u ** 3) * y[i + 1] + (u ** 3 - u ** 2) * h * m[i + 1]


def ease_a(u):
    u = np.clip(u, 0, 1)
    return u * u * (3 - 2 * u)


def led(im, text, y=212, pop=0., rot=0., gr=1., **k):
    return stamp(im, display(text, **k), W / 2, y, gr * (1 + .09 * pop), 1, rot)


# ---------- Szene 1: die Waage ----------
K, X0, TOP = 1.12, 52, 452                                                # Massstab, linker Rand, Oberkante des Bildes


def loch_im_boden(w=1180):
    """Leerer Raum mit Loch in Katzenform, perspektivisch auf den Boden gelegt"""
    im = bg("boden", w)
    h = im.shape[0]
    m = katzenform()
    for e in (-1, 1):                                                     # im flachen Blickwinkel brauchen die Ohren mehr Hoehe
        cv2.fillConvexPoly(m, np.int32([(470 + e * 235, 300), (470 + e * 235, 0), (470 + e * 70, 140)]), 255, cv2.LINE_AA)
    M = cv2.getPerspectiveTransform(np.float32([[0, 0], [1000, 0], [1000, 1000], [0, 1000]]), np.float32([[330, 640], [890, 640], [1020, 1262], [190, 1262]]))
    a = cv2.warpPerspective(m, M, (w, h)).astype(np.float32) / 255
    r = np.random.default_rng(2)                                          # ausgefranster Rand
    d = [cv2.resize(r.normal(0, 1, (h // 14, w // 14)).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC) * 3.5 for _ in "xy"]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    zack = lambda q, k: np.clip(cv2.remap(q, xx + d[0] * k, yy + d[1] * k, cv2.INTER_LINEAR) * 3 - 1, 0, 1)
    hole = zack(a, 1)
    low = zack(cv2.warpAffine(a, np.float32([[1, 0, 0], [0, 1, 62]]), (w, h)), 1.8)
    n = cv2.resize(r.random((h // 5, w // 5)).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)[..., None]
    im = im * (1 - .5 * np.clip(blur(hole, 22) * 1.6, 0, 1) * (1 - hole))[..., None]
    wand = np.array((70, 88, 104), np.float32) * (.45 + .8 * n)           # Bruchkante
    im = mix(im, wand, hole)
    im = mix(im, (10, 9, 12), hole * low)
    for _ in range(150):                                                  # Broesel am Rand
        x, y = r.integers(60, w - 60), r.integers(660, h - 10)
        if .04 < blur_at(hole, x, y) < .5 and hole[y, x] < .1:
            c, q = float(r.uniform(90, 190)), r.uniform(5, 24)
            p = np.c_[np.cos(v := np.sort(r.uniform(0, 6.28, 6))), .7 * np.sin(v)] * q + (x, y)
            cv2.fillConvexPoly(im, np.int32((p + (3, 5)) * 8), (30, 34, 40), cv2.LINE_AA, 3)
            cv2.fillConvexPoly(im, np.int32(p * 8), (c * .84, c * .93, c), cv2.LINE_AA, 3)
    return im


def blur_at(q, x, y, k=45):
    return float(q[max(0, y - k):y + k, max(0, x - k):x + k].mean())


def waage():
    src, cat = Frames(f"{D}/xa", 40, 4), Cat("xa", "aa", 40, 4)
    cat.a = Frames(f"{D}/aa", 96, 4)
    tl = timeline([(48, 98, .88), (98, 100.6, .091)], 30)
    br = len(tl)                                                          # hier bricht der Boden
    n = br + 52
    b1, b2, b3, stop = 16, 30, 43, at(tl, 98)
    loch = loch_im_boden()
    deb = Debris(540, 1420, 95, [(70, 88, 110), (120, 130, 140), (60, 70, 90), (40, 200, 230)], seed=3, up=1300)
    start = Debris(540, 1380, 0, [(0, 0, 0)], seed=8)
    edge = np.clip((np.arange(H) - TOP) / 26, 0, 1)[:, None, None]

    def zahl(i):
        for a, v in ((b3, 8888), (b2, 888), (b1, 88), (0, 8)):
            if i >= a:
                u = ease((i - a) / 7)
                lo = {8888: 888, 888: 88, 88: 8, 8: 0}[v]
                x = round(lo + (v - lo) * u)
                return str(x), a

    def draw(i):
        t = i / FPS
        if i < br:
            p = tl[i]
            g = ease((i - stop) / (br - stop))                            # kurz vor dem Bruch: alles aechzt
            z = K * (1 + .012 * ease(i / stop) + .02 * g)
            M = np.float32([[z, 0, 540 - (X0 + 482) * z], [0, z, H - 1080 * z + 12 * g]])
            im = cv2.warpAffine(src(p), M, (W, H), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
            if g > 0:
                a = 7 * g * g + 1.5 * g
                im = cv2.warpAffine(im, np.float32([[1, 0, a * np.sin(i * 2.3)], [0, 1, a * np.cos(i * 2.9)]]), (W, H), borderMode=cv2.BORDER_REPLICATE)
            im = start.draw(im, t, amount=.8)
            im = camera(im, t, [(0, 46)] + [(b / FPS, a) for b, a in ((b1, 8), (b2, 13), (b3, 20))])
        else:
            u = (i - br) / FPS
            z = 1.04 + .03 * ease(u / 1.2)
            im = cv2.warpAffine(loch, np.float32([[z, 0, 540 - 590 * z], [0, z, H + 6 - loch.shape[0] * z]]), (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            y = 300 * u + 5200 * u * u
            if y < 1500:
                for q in np.linspace(1, 0, 9):                                      # Bewegungsunschaerfe
                    v = max(0, u - q / FPS * .6)
                    c = paste(im, cat.get(100.5), 540 + (545 - X0 - 482) * K * 1.03, H + (560 - 1080) * K * 1.03 + 300 * v + 5200 * v * v, K * 1.03, -16 * v / .3 * .5)
                    acc = c if q == 1 else acc + c
                im = acc / 9
            im = deb.draw(im, u + .03, amount=1.5)
            im = camera(im, t, [(br / FPS, 60)])
        im = im * edge
        if i < stop:
            s, a = zahl(i)
            return led(im, s, pop=max(0, 1 - (i - a) / 5))
        if i < br:
            return led(im, "ONE AT|A TIME", pop=max(0, 1 - (i - stop) / 6), rot=.5 * g * np.sin(i * 2.1))
        if i < br + 14:
            on = (i - br) % 4 < 2
            return led(im, "" if on else "ONE AT|A TIME", rot=5 * np.exp(-(i - br) / 9) * np.sin((i - br) * .9))
        return led(im, "THANK|YOU", color=LEDOK, pop=max(0, 1 - (i - br - 14) / 6))
    return n, draw, dict(b1=b1, b2=b2, b3=b3, stop=stop, bruch=br, danke=br + 14)


# ---------- Szene 2: der Fall ----------
def fels(h, seed, colors, strata=False):
    """Decke oder Erdschicht im Querschnitt: heil und durchbrochen, als (Bild, Deckung)"""
    r = np.random.default_rng(seed)
    n = sum(cv2.resize(r.random((max(2, h // s), W // s)).astype(np.float32), (W, h), interpolation=cv2.INTER_CUBIC) * a for s, a in ((90, .5), (34, .3), (11, .2), (3, .16)))
    yy = np.linspace(0, 1, h)[:, None]
    lay = (yy + (n - .5) * .22) * (len(colors) - 1)
    k = np.clip(lay, 0, len(colors) - 1.001)
    C = np.array(colors, np.float32)
    lo = np.floor(k).astype(int)
    f = np.clip((k - lo - .5) * 7 + .5, 0, 1)[..., None]
    im = (C[lo] * (1 - f) + C[np.minimum(lo + 1, len(colors) - 1)] * f) * (.62 + .66 * n)[..., None]
    for _ in range(h // 5):                                               # Steine
        x, y, s = r.integers(0, W), r.integers(0, h), r.integers(5, 26)
        c = im[y, x] * r.uniform(.7, 1.5)
        cv2.ellipse(im, (int(x), int(y)), (int(s), int(s * r.uniform(.5, .9))), float(r.uniform(0, 180)), 0, 360, c.tolist(), -1, cv2.LINE_AA)
    edge = lambda f0: np.interp(np.arange(W), np.linspace(0, W, 28), r.normal(0, f0, 28))
    top, bot = edge(5), h - 1 + edge(7)
    y = np.arange(h)[:, None]
    a = np.clip(y - top - 8, 0, 1) * np.clip(bot - 8 - y, 0, 1)
    im *= (1 - .55 * np.exp(-(bot - y) / 20) + .35 * np.exp(-(y - top) / 9))[..., None]
    L = 150 + np.interp(np.arange(h), np.linspace(0, h, max(4, h // 26)), r.normal(0, 34, max(4, h // 26)))
    R = 930 + np.interp(np.arange(h), np.linspace(0, h, max(4, h // 26)), r.normal(0, 34, max(4, h // 26)))
    x = np.arange(W)[None]
    gap = np.clip(x - L[:, None], 0, 1) * np.clip(R[:, None] - x, 0, 1)
    dark = 1 - .6 * np.exp(-np.minimum(np.abs(x - L[:, None]), np.abs(x - R[:, None])) / 16)
    return im, a.astype(np.float32), (im * dark[..., None]).astype(np.float32), (a * (1 - gap)).astype(np.float32)


TV = [(82, 582), (555, 592), (555, 861), (93, 872)]                                                                 # Ecken des Fernsehers im Wohnzimmer, 1080 breit


def fall():
    cat = Cat("xa", "aa", 40, 4)
    cat.a = Frames(f"{D}/aa", 96, 4)
    rooms = [bg("wohn"), bg("dino")[:, ::-1].copy(), bg("kern")]
    hs = [r.shape[0] for r in rooms]
    S = [170, 430, 520]
    y0 = [S[0]]
    for k in (1, 2):
        y0.append(y0[-1] + hs[k - 1] + S[k])
    ys = [y0[k] - S[k] for k in range(3)]                                 # Oberkanten der Schichten
    slabs = [fels(S[0], 1, [(120, 150, 175), (150, 160, 168), (205, 214, 220)]),
             fels(S[1], 2, [(70, 105, 150), (40, 62, 92), (58, 82, 116), (34, 48, 70)]),
             fels(S[2], 3, [(38, 50, 72), (30, 34, 52), (24, 30, 78), (20, 60, 190)])]
    keys = [(0, ys[0] - 1330), (.1, ys[0] - 1130), (.48, y0[0] + 80), (1.5, y0[0] + 262), (1.82, ys[1] - 1000), (2.15, y0[1] - 30), (3.1, y0[1] + 70),
            (3.42, ys[2] - 1000), (3.78, y0[2] + 20), (4.55, y0[2] + 130), (5.0, y0[2] + 190)]
    ts = np.arange(0, 5.0, 1 / FPS)
    n = len(ts)
    cam = np.array([kurve(t, keys) for t in np.arange(-1, n + 1) / FPS])
    CY, SC = 960, .8
    foot = CY + (930 - 560) * SC                                          # Unterkante der Schale
    hit = [int(np.argmax(cam[1:] + foot >= y + 20)) for y in ys]
    plunge = 137
    cols = [[(150, 170, 190), (200, 210, 216), (90, 120, 150)], [(50, 76, 112), (70, 100, 140), (36, 50, 74)], [(36, 44, 66), (30, 110, 240), (24, 30, 60)]]
    deb = [Debris(540, foot, 14, c, seed=20 + k, up=700) for k, c in enumerate(cols)]           # vor der Katze
    deh = [Debris(540, foot - 40, 60, c, seed=40 + k, up=1300, spread=640) for k, c in enumerate(cols)]     # hinter der Katze
    lava = Debris(540, 1330, 190, [(40, 150, 255), (30, 90, 250), (120, 220, 255)], seed=31, up=2300, spread=620, tropfen=True)
    tint = [(.94, .98, 1.04), (.92, .9, .86), (.62, .82, 1.16)]
    rim = [((120, 190, 255), (26, -10), .5), ((255, 190, 90), (-26, -18), .75), ((40, 140, 255), (0, 30), 1.35)]
    namen = ("FLOOR|-1", "FLOOR|-99", "EARTH'S|CORE")
    tv = Frames(f"{D}/xa", 40, 4)

    def welt(s, i):
        """Blick in den Schacht ab Hoehe s, ohne Katze"""
        im = np.zeros((H, W, 3), np.float32)
        im[:] = (40, 46, 54)
        for k in range(3):
            a, b = y0[k] - s, y0[k] - s + hs[k]
            if b > 0 and a < H:
                im[max(0, a):min(H, b)] = R[k][max(0, -a):min(hs[k], H - a)]
        for k in range(3):
            a, b = ys[k] - s, ys[k] - s + S[k]
            if b > 0 and a < H:
                c, m = slabs[k][2:] if i >= hit[k] else slabs[k][:2]
                u, v = max(0, -a), min(S[k], H - a)
                m = m[u:v, :, None]
                back = np.array(((52, 60, 70), (22, 30, 44), (16, 26, 70))[k], np.float32)
                z = im[max(0, a):min(H, b)]
                z[:] = back * (1 - m) + c[u:v] * m
        return im
    R = rooms

    def draw(i):
        t = i / FPS
        if TV is not None and i < 62:                                     # im Fernseher laeuft Szene 1
            fr = tv(48 + (i * .5) % 40)
            h, w = fr.shape[:2]
            M = cv2.getPerspectiveTransform(np.float32([[0, 90], [w, 90], [w, 90 + w * .58], [0, 90 + w * .58]]), np.float32(TV))
            m = np.zeros(R[0].shape[:2], np.uint8)
            cv2.fillConvexPoly(m, np.int32(TV), 255, cv2.LINE_AA)
            R[0][:] = mix(R[0], cv2.warpPerspective(fr, M, (W, hs[0])).astype(np.float32) * 1.12 + 10, cv2.GaussianBlur(m, (0, 0), 1).astype(np.float32) / 255)
        s, v = cam[i + 1], (cam[i + 2] - cam[i]) / 2
        im = welt(int(round(s)), i)
        if abs(v) > 7:
            im = cv2.blur(im, (1, int(abs(v) * .55) | 1), borderType=cv2.BORDER_REPLICATE)
        d = np.searchsorted(hit, i, "right") - 1
        d = max(0, d)
        nxt = ease((i - hit[d]) / 8) if d else 1
        tn = np.array(tint[d]) * nxt + np.array(tint[max(0, d - 1)]) * (1 - nxt)
        quick = min(1, abs(v) / 110)
        cy = CY + 16 * np.sin(t * 3.1) - 34 * quick + (0 if i < plunge else 2600 * ((i - plunge) / FPS) ** 2 * 3)
        rot = 5 * np.sin(t * 2.2 + .4) - 4 * quick
        pos = 100.3 + 2.6 * (1 - np.cos(t * 2.4))
        for k in range(3):
            if 0 <= i - hit[k] < 46:
                im = deh[k].draw(im, (i - hit[k]) / FPS + .03, scroll=-(s - cam[hit[k] + 1]) * .55, amount=0)
        if cy < H + 600:
            sh = np.zeros((H, W), np.float32)                             # weicher Schatten hinter der Katze
            cv2.ellipse(sh, (540, int(cy + 60)), (430, 370), 0, 0, 360, .42, -1)
            im = mix(im, (8, 8, 12), blur(sh, 60) * (1 - .6 * quick) * (.5 if d == 2 else 1))
            im = paste(im, cat.get(round(pos * 4) / 4), 540, cy, SC, rot, tint=tn, rim=rim[d], wob=1.6 + 5.5 * quick, t=t)
        for k in range(3):
            if 0 <= i - hit[k] < 46:
                im = deb[k].draw(im, (i - hit[k]) / FPS + .03, scroll=-(s - cam[hit[k] + 1]) * .55, dust=((196, 206, 214), (96, 120, 150), (50, 110, 210))[k], amount=(1.1, .9, .8)[k])
        if d == 2:                                                        # Glut: Funken steigen auf
            r = np.random.default_rng(9)
            for x, y, q, w in zip(r.uniform(0, W, 46), r.uniform(0, H, 46), r.uniform(2, 6, 46), r.uniform(200, 620, 46)):
                yy = (y - w * t) % H
                cv2.circle(im, (int(x + 22 * np.sin(t * 3 + y)), int(yy)), int(q), (110, 210, 255), -1, cv2.LINE_AA)
        if i >= plunge + 7:
            im = lava.draw(im, (i - plunge - 7) / FPS + .02, dust=(40, 140, 255), amount=1.3)
        im = camera(im, t, [(h / FPS, a) for h, a in zip(hit, (48, 52, 56))] + [((plunge + 7) / FPS, 50)])
        return led(im, namen[d], y=168, gr=.8, pop=max(0, 1 - (i - hit[d]) / 7), color=LED if d < 2 else (20, 130, 255))
    return n, draw, dict(w1=hit[0], w2=hit[1], w3=hit[2], platsch=plunge + 7)


# ---------- Szene 3: Weltall ----------
def erde(d=420):
    """Erdkugel, freigestellt, mit dem Loch in Katzenform"""
    im = cv2.imread(f"{D}/bg/erde.png")
    g = cv2.GaussianBlur(im.max(2), (0, 0), 3)
    c, _ = cv2.findContours((g > 26).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    (x, y), r = cv2.minEnclosingCircle(max(c, key=cv2.contourArea))
    r *= .985
    k = d / 2 / r
    M = np.float32([[k, 0, d / 2 + 30 - x * k], [0, k, d / 2 + 30 - y * k]])
    e = cv2.warpAffine(im, M, (d + 60, d + 60), flags=cv2.INTER_AREA).astype(np.float32)
    yy, xx = np.mgrid[0:d + 60, 0:d + 60] - (d / 2 + 30)
    q = np.hypot(xx, yy) / (d / 2)
    a = np.clip((1 - q) * d / 2, 0, 1).astype(np.float32)
    m = katzenform().astype(np.float32) / 255
    k = d * .58 / 1000
    hole = cv2.warpAffine(m, np.float32([[k, 0, d / 2 + 30 - 500 * k], [0, k, d / 2 + 30 - 510 * k]]), (d + 60, d + 60), flags=cv2.INTER_AREA)
    e = mix(e, (30, 120, 255), np.clip(blur(hole, 9) * 1.5, 0, 1) * (1 - hole) * .95)      # gluehender Rand
    inn = np.clip(hole - cv2.warpAffine(blur(hole, 5), np.float32([[1, 0, 5], [0, 1, 7]]), (d + 60, d + 60)), 0, 1)
    e = mix(e, (14, 10, 22), hole)
    e = mix(e, (40, 110, 240), inn * .8)
    return e, a


def weltall():
    cat = Cat("xb", "ab", 156, 6)
    cat.a = Frames(f"{D}/ab", 160, 6)
    sky, (glb, ga) = bg("all", 1240), erde()
    halo = np.zeros((glb.shape[0] + 200,) * 2, np.float32)
    cv2.circle(halo, (halo.shape[0] // 2,) * 2, 214, 1., -1)
    halo = blur(halo, 26)
    n, gut = 144, 80
    kilo = 26
    licht = np.clip((np.arange(1092) + 10) / 640, 0, 1)[None, :, None] ** .8       # Sonne von rechts, links verschwindet die Katze im Schatten
    yy, xx = np.mgrid[0:1080, 0:1092].astype(np.float32)                 # die Aufnahme schneidet die Katze links ab: Ruecken runden, Schwanz weg
    q = np.sqrt(((xx - 440) / 428) ** 2 + (np.minimum(yy - 585, 0) / 440) ** 2)
    wanne = np.clip((xx - 14 - .2 * np.maximum(yy - 620, 0) - .0016 * np.maximum(yy - 700, 0) ** 2) / 3, 0, 1)      # linke Wannenwand laeuft nach unten schraeg zu
    saum = wanne * np.where(xx < 440, np.clip((1 - q) * 60, 0, 1), 1) * np.clip((744 + .78 * xx - yy) / 5 + np.clip(xx - 230, 0, 99), 0, 1)

    @functools.lru_cache(4)
    def katze(pos):
        c, a = cat.get(pos)
        a = np.clip((cv2.GaussianBlur(a, (0, 0), 3.2) - .42) / .3, 0, 1)   # Kante glaetten
        return (c * (.1 + 1.0 * licht)).astype(np.float32), (a * saum).astype(np.float32)

    def kugel(im, t, vorn):
        w = -np.pi / 2 - .35 + 2 * np.pi * (t - .1) / 3.0                  # Umlauf: hinten herum, dann vorn vorbei
        z = np.sin(w)
        if (z > 0) != vorn:
            return im
        x, y, s = 545 + 385 * np.cos(w), 985 + 395 * z + 30 * np.cos(w), .70 + .16 * z
        im = stamp(im, (np.full((*halo.shape, 3), (255, 170, 90), np.float32), halo * .55), x, y, s)
        if vorn:
            sh = np.zeros((H, W), np.float32)
            cv2.circle(sh, (int(x - 26), int(y + 46)), int(200 * s), .5, -1)
            im = mix(im, (6, 6, 12), blur(sh, 26))
        return stamp(im, (glb, ga), x, y, s, 1, 12 * t)

    def draw(i):
        t = i / FPS
        z = 1 + .05 * t / 4.6
        im = cv2.warpAffine(sky, np.float32([[z, 0, 540 - 620 * z], [0, z, 830 - sky.shape[0] / 2 * z - 14 * t]]), (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101) * .8
        im = kugel(im, t, False)
        cy = 985 + 16 * np.sin(t * 1.7) - 300 * (1 - ease((t + .25) / .75))
        im = paste(im, katze(round((160.3 + 8 * i / n) * 6) / 6), 560, cy, .92 + .04 * t / 4.8, 2.2 * np.sin(t * 1.3), tint=(1.0, 1.0, 1.04),
                   rim=((190, 225, 255), (20, 6), .5))
        im = kugel(im, t, True)
        if i < kilo:
            return led(im, "...")
        if i < gut:
            return led(im, "0.0", pop=max(0, 1 - (i - kilo) / 6))
        return led(im, "PERFECT|WEIGHT", color=LEDOK, pop=max(0, 1 - (i - gut) / 7))
    return n, draw, dict(kilo=kilo, gut=gut)


SCENES = dict(heavy_1=waage, heavy_2=fall, heavy_3=weltall)
