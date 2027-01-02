"""Battle Cats 01: ein Kampf, drei Szenen. Auftritt -> Schlagabtausch -> Konter und K.O.
VFX_SRC enthaelt die Zwischenbilder aus TEILE, m (Masken einzelner Quellbilder) und mk (Masken 332-347, Faktor 5)."""
import functools, os
import cv2, numpy as np
from vfx import *

D = os.environ["VFX_SRC"]
GOLD, VIO, INK, PAPER = (60, 205, 255), (255, 70, 170), (14, 10, 12), (240, 248, 252)     # BGR
AY, AH = 322, 1010                                                       # Arena: Oberkante, Hoehe
VW = W * 1080 / AH                                                       # so breit ist der Ausschnitt in der Quelle
K = W / VW
JP = next((p for p in ("/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf", "C:/Windows/Fonts/YuGothB.ttc") if os.path.exists(p)), None)


# ---------- Quelle ----------
@functools.lru_cache(4)
def _read(f, flag=1):
    return cv2.imread(f, flag)


TEILE = (("ra", 80, 130, 4), ("r1", 168, 270, 2), ("r2", 274, 333, 2), ("rk", 332, 347, 5), ("r3", 345, 384, 2))


def quelle(pos):
    d, a, b, k = next(q for q in TEILE if pos <= q[2] and not (q[0] == "rk" and pos >= 345.5))
    return _read(f"{D}/{d}/{int(np.clip(round((pos - a) * k), 0, (b - a) * k + k - 1)) + 1:08d}.png")


@functools.lru_cache(2)
def _masken():
    return sorted(int(f[:4]) for f in os.listdir(f"{D}/m"))


def maske(pos):
    if 332 <= pos <= 347:
        return _read(f"{D}/mk/{round((pos - 332) * 5) + 1:08d}.png", 0)
    return _read(f"{D}/m/{min(_masken(), key=lambda x: abs(x - pos)):04d}.png", 0)


def legen(im, x0, z=1., cx=.5, cy=.5, border=cv2.BORDER_REPLICATE):
    """Quellbild in die Arena legen, z = Zoom um den Punkt (cx, cy) der Arena"""
    k = K * z * 1536 / im.shape[1]
    px, py = cx * W, cy * AH
    M = np.float32([[k, 0, px - (x0 * K + px) * z], [0, k, py - py * z]])
    return cv2.warpAffine(im, M, (W, AH), flags=cv2.INTER_CUBIC if im.ndim == 3 else cv2.INTER_LINEAR, borderMode=border)


def kater(rgb, a, schwelle=48):
    """Maske in grau und schwarz trennen: Helligkeit entscheidet"""
    l = cv2.GaussianBlur(cv2.cvtColor(np.clip(rgb, 0, 255).astype(np.uint8), cv2.COLOR_BGR2GRAY), (0, 0), 6).astype(np.float32)
    g = np.clip((l - schwelle) / 14, 0, 1)
    return a * g, a * (1 - g)


# ---------- Anime-Bausteine ----------
def strahlen(x, y, seed, n=90, r0=300, r1=520, w=.035, h=AH):
    """Fokuslinien, die auf den Punkt zulaufen. Deckung 0..1"""
    r, a = np.random.default_rng(seed), np.zeros((h, W), np.uint8)
    for t in np.sort(r.uniform(0, 2 * np.pi, n)):
        d, b = r.uniform(r0, r1), r.uniform(.25, 1) * w
        p = [(x + d * np.cos(t), y + d * np.sin(t))] + [(x + 2200 * np.cos(t + s * b), y + 2200 * np.sin(t + s * b)) for s in (-1, 1)]
        cv2.fillConvexPoly(a, np.round(np.array(p) * 16).astype(np.int32), 255, cv2.LINE_AA, 4)
    return a.astype(np.float32) / 255


def zacken(x, y, r, n, seed, s=.5):
    """Gezackter Trefferstern"""
    g, a = np.random.default_rng(seed), np.zeros((AH, W), np.uint8)
    p = [(x + q * np.cos(t), y + q * np.sin(t)) for j in range(2 * n) for t, q in [(np.pi * j / n + seed, r * (g.uniform(.75, 1.25) if j % 2 == 0 else s * g.uniform(.8, 1.1)))]]
    cv2.fillPoly(a, [np.round(np.array(p) * 16).astype(np.int32)], 255, cv2.LINE_AA, 4)
    return a.astype(np.float32) / 255


def sichel(im, n, x, y, r, ang, color, dauer=7):
    """Schlagbogen: leuchtende Sichel, die durch das Bild zieht"""
    if not 0 <= n < dauer:
        return im
    u = (n + 1) / dauer
    a = np.zeros((AH, W), np.uint8)
    x, y = x - r * .9 * np.cos(np.radians(ang)), y - r * .9 * np.sin(np.radians(ang))
    t = np.radians(np.linspace(ang - 95 + 75 * ease(u), ang - 95 + 185 * ease(min(1, u * 1.7)), 40))
    q = np.sin(np.linspace(0, np.pi, 40)) ** .8 * r * .13 * (1 - u * .8)
    c = np.array([np.cos(t), np.sin(t)]).T
    p = np.r_[(x, y) + c * (r + q)[:, None], ((x, y) + c * (r - q)[:, None])[::-1]]
    cv2.fillPoly(a, [np.round(p * 16).astype(np.int32)], 255, cv2.LINE_AA, 4)
    a = a.astype(np.float32) / 255
    im = np.clip(im + np.array(color, np.float32) * (blur(a, 24) * 1.3 * (1 - u * .6))[..., None], 0, 255)
    return mix(mix(im, color, np.clip(blur(a, 7) * 1.6, 0, 1) * (1 - u * .6)), (255, 255, 255), a * (1 - u * .4))


def treffer(im, n, x, y, color, gross=False, seed=0):
    """Stern, Druckwelle, Funken"""
    dauer = 16 if gross else 9
    if not 0 <= n < dauer:
        return im
    u = (n + 1) / dauer
    R = 420 if gross else 230
    if n < (6 if gross else 4):
        z = zacken(x, y, R * (.55 + .5 * ease((n + 1) / 3)), 11, seed + n // 2)
        im = np.clip(im + np.array(color, np.float32) * (blur(z, 30) * .9)[..., None], 0, 255)
        im = mix(im, INK, zacken(x, y, R * (.6 + .5 * ease((n + 1) / 3)), 11, seed + n // 2) * .9)
        im = mix(im, color, z)
        im = mix(im, (255, 255, 255), zacken(x, y, R * .55 * (.55 + .5 * ease((n + 1) / 3)), 9, seed + 3 + n // 2))
    a = np.zeros((AH, W), np.float32)
    e = 1 - (1 - u) ** 3
    cv2.ellipse(a, (int(x), int(y)), (int(R * 2.1 * e), int(R * 1.5 * e)), -12, 0, 360, 1., max(1, int(46 * (1 - u) ** 1.5)), cv2.LINE_AA)
    im = np.clip(im + np.array(color, np.float32) * (blur(a, 9) * .9 * (1 - u))[..., None], 0, 255)
    r, a = np.random.default_rng(seed + 50), np.zeros((AH, W), np.uint8)
    for _ in range(46 if gross else 20):
        t, v, b = r.uniform(0, 2 * np.pi), r.uniform(.3, 1) * R * 2.3, r.uniform(3, 9) * (1 - u)
        p0, p1 = (v * max(0, e - .16) + 30), v * e + 40
        cv2.line(a, (int((x + p0 * np.cos(t)) * 8), int((y + p0 * np.sin(t) + 160 * u * u) * 8)), (int((x + p1 * np.cos(t)) * 8), int((y + p1 * np.sin(t) + 160 * u * u) * 8)), 255, max(1, round(b)), cv2.LINE_AA, 3)
    a = a.astype(np.float32) / 255 * (1 - u * u)
    return mix(np.clip(im + np.array(color, np.float32) * blur(a, 10)[..., None] * 1.2, 0, 255), (225, 250, 255), a)


def impact(im, a, n, x, y, seed):
    """Impact Frames: erst Tusche auf Weiss, dann Weiss auf Schwarz, dann Rot. Je zwei Bilder.
    Der graue Kater ist immer hell, der schwarze immer dunkel, damit man beide sofort erkennt."""
    a = np.clip((cv2.GaussianBlur(a, (0, 0), 3) - .4) / .2, 0, 1)
    g, s = kater(im, a, 36)
    g = np.clip((cv2.GaussianBlur(g, (0, 0), 5) - .42) / .16, 0, 1) * a
    l = cv2.GaussianBlur(cv2.cvtColor(np.clip(im, 0, 255).astype(np.uint8), cv2.COLOR_BGR2GRAY).astype(np.float32), (0, 0), 4)
    schatten = np.clip((blur(l, 60) - l - 13) / 5, 0, 1) * g                      # grosse Schattenflaechen im hellen Fell
    glanz = np.clip((l - blur(l, 50) - 7) / 5, 0, 1) * (a - g).clip(0, 1)
    k = min(2, n // 2)
    grund, tusche, hell, dunkel, rand = ((PAPER, INK, PAPER, INK, INK), (INK, PAPER, PAPER, (40, 20, 215), PAPER), ((40, 20, 225), INK, (70, 230, 255), INK, PAPER))[k]
    o = np.empty_like(im)
    o[:] = grund
    o = mix(o, tusche, strahlen(x, y, seed + k, 110, 330, 620, .035))
    o = mix(o, rand, np.clip(blur(a, 6) * 2.6, 0, 1))
    o = mix(o, hell, g)
    o = mix(o, dunkel, (a - g).clip(0, 1))
    o = mix(o, INK, schatten)
    o = mix(o, rand if k != 1 else INK, glanz)
    kante = np.clip(blur(g, 3) * 2, 0, 1) * (a - g).clip(0, 1)                 # Trennlinie, wo sich beide beruehren
    o = mix(o, PAPER if k != 1 else INK, kante)
    o = mix(o, INK, zacken(x, y, 205, 11, seed + k))
    return mix(o, (70, 225, 255) if k < 2 else (255, 255, 255), zacken(x, y, 165, 11, seed + k))


@functools.lru_cache(2)
def rauschen(seed):
    r = np.random.default_rng(seed)
    o = sum(cv2.resize(r.random((1024 // s, 512 // s)).astype(np.float32), (512, 1024), interpolation=cv2.INTER_CUBIC) * w for s, w in ((64, .5), (32, .3), (16, .2)))
    return (o - o.min()) / (o.max() - o.min())


def aura(im, a, t, color, kern, staerke=1., seed=1):
    """Flammenaura, die hinter dem Kater hochzieht"""
    s = 4
    m = cv2.resize(a, (W // s, AH // s), interpolation=cv2.INTER_AREA)
    h, w = m.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    N = rauschen(seed)
    f = np.zeros_like(m)
    for k in range(12):
        d = k * 3.4
        sx = (N[((yy * 1.5 + t * 210) % 1024).astype(int), (xx % 512).astype(int)] - .5) * d * 1.3
        f = np.maximum(f, cv2.remap(m, xx + sx, yy + d, cv2.INTER_LINEAR) * (1 - k / 12.) ** .8)
    f = np.clip(f * 1.5 - .75 * N[((yy * 2.4 + t * 420) % 1024).astype(int), ((xx * 1.6) % 512).astype(int)], 0, 1)
    f = cv2.resize(cv2.GaussianBlur(f, (0, 0), 1.1), (W, AH), interpolation=cv2.INTER_CUBIC)
    g = np.clip(f, 0, 1) * (1 - a) * staerke
    im = np.clip(im + np.array(color, np.float32) * (blur(g, 30) * .9 * (1 - a * .75))[..., None], 0, 255)
    im = mix(im, color, np.clip(g * 1.5, 0, .92))
    return mix(im, kern, np.clip(g * 2.4 - 1.25, 0, 1))


@functools.lru_cache(60)
def schrift_jp(text, size, fill=(255, 255, 255), edge=INK):
    """Lautmalerei in Katakana, fett und gekippt"""
    f = ImageFont.truetype(JP, size)
    w, h = int(f.getlength(text)) + 160, int(size * 1.5) + 60
    im = Image.new("RGBA", (w, h), (*edge[::-1], 0))
    for st, c in ((int(size * .15), edge), (int(size * .055), fill)):
        ImageDraw.Draw(im).text((80, h / 2), text, font=f, fill=(*c[::-1], 255), stroke_width=st, stroke_fill=(*c[::-1], 255), anchor="lm")
    a = cv2.warpAffine(np.asarray(im).astype(np.float32), np.float32([[1, -.22, .11 * h], [0, 1, 0]]), (w, h), flags=cv2.INTER_LINEAR)
    al = a[..., 3:] / 255
    return np.where(al > 0, a[..., 2::-1], 0).astype(np.float32) if False else a[..., 2::-1].copy(), al[..., 0]


def laut(im, n, text, x, y, size, rot, fill=(255, 255, 255), dauer=18):
    if not 0 <= n < dauer or not JP:
        return im
    j = np.random.default_rng(n // 2).uniform(-5, 5, 2) * (n < 10)
    return stamp(im, schrift_jp(text, size, fill), x + j[0], y + j[1], 1 + .6 * (1 - ease((n + 1) / 3)) + .006 * n, 1 - ease((n - dauer + 5) / 5), rot)


def wort(im, n, text, y, size, fill=YELLOW, edge=(20, 14, 120), dauer=999, x=W / 2, rot=-4., st=None):
    """Ansage knallt herein"""
    if not 0 <= n < dauer:
        return im
    return stamp(im, label(text, size, fill, st or max(8, size // 14), edge), x, y, 1 + .9 * (1 - ease((n + 1) / 4)) + .0015 * n, 1 - ease((n - dauer + 4) / 4), rot)


# ---------- Anzeige oben und unten ----------
@functools.lru_cache(2)
def portraet(wer):
    """Kopf freigestellt: (Bild, Deckung) 300 x 300"""
    if wer == "grau":
        im, m, (x, y, s), (ox, oy) = _read(f"{D}/p_grau.png"), _read(f"{D}/p_grau_m.png", 0), (375, 18, 420), (380, 0)
        P = (58, 82), (130, 112), (210, 124), (290, 118), (360, 88), (440, 46), (412, 130), (400, 160), (418, 215), (418, 290), (414, 365), (470, 440), (530, 530), (560, 720), (-60, 720), (-60, 470), (0, 425), (100, 395), (150, 360), (140, 240), (112, 150)
    else:
        im, m, (x, y, s), (ox, oy) = _read(f"{D}/p_schwarz.png"), _read(f"{D}/p_schwarz_m.png", 0), (385, 262, 470), (380, 180)
        P = (72, 158), (110, 168), (170, 210), (228, 262), (300, 250), (365, 262), (400, 215), (450, 170), (520, 140), (556, 200), (588, 300), (604, 500), (606, 760), (190, 760), (130, 480), (128, 350), (105, 250)
    pm = np.zeros(m.shape, np.uint8)
    cv2.fillPoly(pm, [np.round(np.array(P) * 16 * .8125 + np.array((ox, oy)) * 16).astype(np.int32)], 255, cv2.LINE_AA, 4)
    m = np.minimum(m.astype(np.float32), cv2.GaussianBlur(pm, (0, 0), 1.6)) / 255
    c, a = im[y:y + s, x:x + s].astype(np.float32), m[y:y + s, x:x + s]
    if wer == "schwarz":                                                   # aufhellen, sonst verschluckt ihn die Tafel
        c = 255 * (c / 255) ** .72
    return cv2.resize(c, (300, 300), interpolation=cv2.INTER_CUBIC), cv2.resize(a, (300, 300), interpolation=cv2.INTER_AREA)


@functools.lru_cache(4)
def tafel(oben):
    """Hintergrund der Anzeige mit Farbverlauf und Rasterpunkten"""
    h = AY + 20 if oben else H - AY - AH + 20
    yy, xx = np.mgrid[0:h, 0:W].astype(np.float32)
    u = np.clip(xx / W if oben else 1 - xx / W, 0, 1)[..., None]
    a, b = ((120, 78, 20), (28, 18, 12)) if oben else ((96, 22, 78), (22, 10, 20))
    im = np.array(a, np.float32) * (1 - u) + np.array(b, np.float32) * u
    d = np.hypot((xx + 12 * ((yy // 24) % 2)) % 24 - 12, yy % 24 - 12)
    im += (np.clip(8.5 * (1 - u[..., 0]) - d, 0, 1) * 26)[..., None]
    return im


def anzeige(im, oben, hp, spur, i, stoss=99, super_=0., text=None, grau=0.):
    """Name, Portraet, Lebensbalken und Energie. Oben der graue, unten der schwarze Kater."""
    T = tafel(oben)
    h = T.shape[0]
    yy, xx = np.mgrid[0:h, 0:W].astype(np.float32)
    k = (h - 26 + 14 * (xx / W * 2 - 1) - yy) if oben else (yy - 26 + 14 * (xx / W * 2 - 1))     # schraege Kante zur Arena
    a = np.clip(k, 0, 1)
    y0 = 0 if oben else H - h
    jx = 16 * np.exp(-stoss / 4) * np.sin(stoss * 2.3) if stoss < 20 else 0
    P = im[y0:y0 + h]
    P[:] = P * (1 - a[..., None]) + T * a[..., None]
    linie = np.clip(5 - np.abs(k - 2), 0, 1)
    P[:] = mix(P, GOLD if oben else VIO, linie)
    rgb, al = portraet("grau" if oben else "schwarz")
    c = GOLD if oben else VIO
    px, py = (150, h - 170) if oben else (W - 150, 178)
    hg = np.zeros((h, W), np.float32)
    cv2.circle(hg, (px, py), 122, 1., -1, cv2.LINE_AA)
    P[:] = mix(P, INK, cv2.GaussianBlur(hg, (0, 0), 5))
    cv2.circle(hg, (px, py), 122, 0., -1), cv2.circle(hg, (px, py), 118, 1., -1, cv2.LINE_AA)
    P[:] = mix(P, tuple(v * .55 for v in c), hg)
    if stoss < 12:                                                         # Treffer: Portraet blitzt rot
        rgb = mix(rgb, (40, 30, 255), np.full(al.shape, .6 * (1 - stoss / 12), np.float32))
    if grau:
        rgb = rgb * (1 - grau) + rgb.mean(2, keepdims=True) * .6 * grau
    lay = (rgb, al * np.clip((np.hypot(*(np.mgrid[0:300, 0:300] - 150.)) < 400), 0, 1).astype(np.float32))
    full = np.zeros((h, W), np.float32)                                    # Kopf ragt oben aus dem Kreis, unten nicht
    cv2.circle(full, (px, py), 118, 1., -1, cv2.LINE_AA)
    full[:py] = np.maximum(full[:py], (np.abs(xx[:py] - px) < 118))
    M = np.float32([[.86, 0, px - 129 + jx], [0, .86, py - 146]])
    A = cv2.warpAffine(lay[1], M, (W, h)) * full
    P[:] = P * (1 - A[..., None]) + cv2.warpAffine(lay[0], M, (W, h)) * A[..., None]
    r = np.zeros((h, W), np.float32)
    cv2.circle(r, (px, py), 118, 1., 7, cv2.LINE_AA)
    r[:py - 30] = 0
    P[:] = mix(P, c, r)
    # Balken: laeuft zum Portraet hin leer
    x0, x1, by, bh = (296, W - 46, h - 166, 62) if oben else (46, W - 296, 108, 62)
    lab = label("SOFA OWNER" if oben else "CHALLENGER", 62, (255, 255, 255), 7)
    w = lab[1].shape[1]
    P[:] = stamp(P, lab, x0 + w / 2 - 12 if oben else x1 - w / 2 + 12, by - 50)
    sl = 16
    quad(P, x0 - 9 + jx, by - 9, x1 + 9 + jx, by + bh + 9, (250, 250, 250), 1, sl + 4)
    quad(P, x0 - 3 + jx, by - 3, x1 + 3 + jx, by + bh + 3, INK, 1, sl + 1)
    quad(P, x0 + jx, by, x1 + jx, by + bh, (34, 26, 92), 1, sl)
    L = x1 - x0

    def voll(v, c, **q):
        if v > .004:
            quad(P, x0 + jx if oben else x1 - L * v + jx, by + q.get("o", 0), (x0 + L * v if oben else x1) + jx, by + q.get("u", bh), c, q.get("al", 1), sl * (q.get("u", bh) - q.get("o", 0)) / bh)
    voll(spur, (235, 245, 255))
    f = (70, 225, 90) if hp > .5 else (40, 200, 255) if hp > .2 else ((50, 40, 255) if i // 5 % 2 else (90, 110, 255))
    voll(hp, f)
    voll(hp, (255, 255, 255), o=7, u=21, al=.4)
    # Energie
    ey = by + bh + 24
    quad(P, x0 - 4, ey - 4, x0 + L * .62 + 4 if oben else x1 + 4, ey + 24, INK, 1, 6) if oben else quad(P, x1 - L * .62 - 4, ey - 4, x1 + 4, ey + 24, INK, 1, 6)
    if super_ > 0:
        c2 = (255, 210, 70) if super_ < 1 else ((255, 255, 255) if i // 3 % 2 else GOLD)
        quad(P, x0 if oben else x1 - L * .62 * super_, ey, x0 + L * .62 * super_ if oben else x1, ey + 20, c2, 1, 5)
        if super_ >= 1:
            P[:] = stamp(P, label("MAX", 50, GOLD, 7), x0 + L * .62 + 80 if oben else x1 - L * .62 - 80, ey + 8, 1 + .06 * np.sin(i * .8))
    if text:
        P[:] = stamp(P, label(text, 64, (255, 255, 255), 9, (20, 14, 120)), (x0 + x1) / 2, by + bh / 2 + 2)
    return im


def hp_am(i, hits, start):
    """hits: (Ausgabebild, Verlust). Liefert Wert, nachlaufenden Wert und Bilder seit dem letzten Treffer"""
    hp = start - sum(l for h, l in hits if i >= h)
    tr = start - sum(l * ease((i - h - 12) / 12) for h, l in hits)
    return max(0, hp), max(0, tr), min([i - h for h, _ in hits if i >= h] or [99])


def ablauf(teile):
    """(von, bis, tempo) oder (position, bilder) fuer Stillstand -> Position je Ausgabebild, Marken der Stillstaende"""
    o, m = [], {}
    for q in teile:
        if len(q) == 2:
            m[q[0]] = len(o)
            o += [q[0]] * q[1]
        else:
            a, b, v = q
            o += list(a + v * (np.arange(max(1, round((b - a) / v))) + 1))
    return o, m


def film(im):
    """Kontrast und Farbe wie im Anime, leicht geschaerft"""
    im = cv2.addWeighted(im, 1.35, cv2.GaussianBlur(im, (0, 0), 1.8), -.35, 0).astype(np.float32)
    g = im.mean(2, keepdims=True)
    im = g + (im - g) * 1.18
    return np.clip((im - 128) * 1.08 + 128, 0, 255)


def punkt(x, y, x0, z=1., cx=.5, cy=.5):
    """Quellkoordinate (1536 breit) -> Arena"""
    X, Y = (x - x0) * K, y * K
    return cx * W + (X - cx * W) * z, cy * AH + (Y - cy * AH) * z


def rahmen(arena, i, og, os_, t, hits, sg=0., ss=0., tu=None, grau=0.):
    """Arena, Kameraruckeln und beide Anzeigen zusammensetzen"""
    im = np.zeros((H, W, 3), np.float32)
    im[AY:AY + AH] = arena
    im[:AY], im[AY + AH:] = arena[0], arena[-1]
    im = camera(im, t, hits)
    im = anzeige(im, True, *og[:2], i, og[2], sg)
    return anzeige(im, False, *os_[:2], i, os_[2], ss, tu, grau)


# ---------- Szene 1: Auftritt ----------
def auftritt():
    tl, _ = ablauf([(87, 111.5, .46), (111.5, 115.5, .4)])
    a, b = len(tl), len(tl) + 50                                            # a: VS, b: Kampf
    tl2, _ = ablauf([(115.5, 124, .3)])
    n = b + len(tl2)

    def vs(i):
        u = i - a
        im = np.zeros((AH, W, 3), np.float32)
        yy, xx = np.mgrid[0:AH, 0:W].astype(np.float32)
        d = (xx - W / 2) * .55 + (yy - AH / 2)                                # Trennlinie schraeg
        o = np.clip(-d / 2, 0, 1)
        lin = lambda sgn, c0, c1, seed: np.array(c0, np.float32) * (1 - (S := (np.sin((xx * .25 + yy * sgn) * .05 + seed + sgn * u * .35) * .5 + .5) ** 3 * .6)[..., None]) + np.array(c1, np.float32) * S[..., None]
        im = lin(1, (120, 60, 10), (70, 190, 255), 1) * o[..., None] + lin(-1, (70, 10, 50), (230, 60, 190), 4) * (1 - o)[..., None]
        for wer, sx, sy, sc, ri, seite in (("grau", 330, 330, 2.5, -1, o), ("schwarz", 760, 730, 2.35, 1, 1 - o)):
            rgb, al = portraet(wer)
            k = 1 - ease((u + 1) / 6)
            X = sx + ri * (900 * k) - ri * u * .9
            M = np.float32([[sc, 0, X - 150 * sc], [0, sc, sy - 150 * sc]])
            A = cv2.warpAffine(al, M, (W, AH), flags=cv2.INTER_CUBIC)
            A = np.clip((cv2.GaussianBlur(A, (0, 0), 2.5) - .4) / .25, 0, 1)
            fade = np.clip((150 * sc * .97 - np.abs(yy - sy)) / 60, 0, 1)
            A = A * seite * np.where(yy > sy, fade, 1)
            R = np.clip(cv2.GaussianBlur(A, (0, 0), 9) * 2.2, 0, 1) * seite * np.where(yy > sy, fade, 1)
            im = mix(im, INK, R)
            C = cv2.warpAffine(rgb, M, (W, AH), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
            im = im * (1 - A[..., None]) + np.clip(C * 1.12, 0, 255) * A[..., None]
        im = mix(im, (255, 255, 255), np.clip(8 - np.abs(d), 0, 1))
        im = mix(im, (60, 235, 255), np.clip(3 - np.abs(np.abs(d) - 14), 0, 1))
        if u >= 6:
            im = treffer(im, u - 6, W / 2, AH / 2, (60, 200, 255), True, 5)
            im = wort(im, u - 6, "VS", AH / 2 + 40, 300, rot=-8)
        return im

    def draw(i):
        t = i / FPS
        fuell = ease((i - 2) / 22)
        o = (fuell, fuell, 99)
        if a <= i < b:
            return rahmen(vs(i), i, o, o, t, [(a / FPS, 20), ((a + 6) / FPS, 50)])
        pos = tl[i] if i < a else tl2[i - b]
        z = 1 + .16 * ease(i / a) if i < a else 1.16 - .1 * ease((i - b) / 10)
        x0 = 150 if i < a else 130
        im = film(legen(quelle(pos), x0, z, .42, .45).astype(np.float32))
        al = legen(maske(pos), x0, z, .42, .45).astype(np.float32) / 255
        if i < a:
            g, s = kater(im, al)
            im = im * (1 - .45 * ease(i / 20) * (1 - al))[..., None]
            im = aura(im, s, t, VIO, (255, 215, 245), ease(i / 14), 2)
            im = mix(im, INK, strahlen(460, 420, 3 + i // 3, 70, 560, 800, .03) * .8 * ease(i / 14))
            im = wort(im, i - 5, "A CHALLENGER", 100, 92, (255, 255, 255), (110, 10, 70), rot=-3)
            im = wort(im, i - 11, "APPROACHES", 196, 92, (255, 255, 255), (110, 10, 70), rot=-3)
        else:
            im = mix(im, INK, strahlen(W / 2, AH / 2, 9 + i // 2, 80, 620, 820, .03) * .75)
            im = wort(im, i - b - 1, "FIGHT!", 430, 250, dauer=len(tl2) - 1)
        return rahmen(im, i, o, o, t, [(b / FPS, 40)])
    return n, draw, dict(vs=a, slam=a + 6, fight=b)


# ---------- Szene 2: Schlagabtausch ----------
#       Bild: (Treffpunkt in der Quelle, Winkel, von grau?, Verlust, gross?, Lautmalerei)
HIEBE = {176: ((760, 150), -50, True, .07, False, None), 192: ((960, 545), 20, True, .07, False, None),
         202: ((430, 290), 200, False, .36, True, ("バキッ!!", 610, 150)), 214: ((940, 210), -35, True, .09, False, None),
         250: ((870, 520), 10, True, .09, False, None), 262: ((655, 470), 190, False, .32, True, ("ドゴォ!!", 600, 150))}


def kampf():
    T, p = [], 170.
    for h, q in HIEBE.items():
        gr = q[4]
        ruhig = h - (4 if gr else 2)
        T += [(p, ruhig, .95), (ruhig, h, .42), (h, 13 if gr else 5)]
        p = h
    tl, m = ablauf(T + [(262, 269, .5)])
    n = len(tl)
    hg = [(m[h], q[3]) for h, q in HIEBE.items() if not q[2]]
    hs = [(m[h], q[3]) for h, q in HIEBE.items() if q[2]]
    kam = [(m[h] / FPS, 60 if q[4] else 22) for h, q in HIEBE.items()]

    def draw(i):
        t, pos = i / FPS, tl[i]
        nah = next((h for h in reversed(HIEBE) if i >= m[h]), None)
        x0 = float(np.interp(pos, (170, 200, 240, 269), (170, 200, 190, 170)))
        d = i - m[nah] if nah else 99
        z = 1.03 + (.07 if nah and HIEBE[nah][4] else .05) * np.exp(-d / 7)
        roh = legen(quelle(pos), x0, z).astype(np.float32)
        im = film(roh)
        k = sum(i >= m[h] for h in HIEBE)
        energie = min(.85, .2 + .13 * k), min(.7, .1 * k)
        if nah:
            (hx, hy), ang, vg, _, gr, lt = HIEBE[nah]
            x, y = punkt(hx, hy, x0, z)
            c = GOLD if vg else VIO
            if gr and d < 6:
                return rahmen(impact(roh, legen(maske(pos), x0, z).astype(np.float32) / 255, d, x, y, nah), i, hp_am(i, hg, 1), hp_am(i, hs, 1), t, kam, *energie)
            e = d - 6 if gr else d
            if gr and e < 16:
                im = mix(im, INK, strahlen(x, y, nah + i // 2, 90, 420, 640, .035) * (1 - e / 16) * .85)
            im = treffer(im, e, x, y, c, gr, nah)
            im = sichel(im, d if not gr else e, x, y, 460 if gr else 330, ang, c, 8)
            if gr and e < 8:
                im = chroma_a(im, .012 * (1 - e / 8))
            if lt:
                im = laut(im, d - 5, lt[0], lt[1], lt[2], 190, 8, GOLD if vg else (255, 190, 245), 24)
        if k >= 2:
            d2 = i - max(m[h] for h in HIEBE if i >= m[h])
            im = stamp(im, label(f"{k} HITS", 96, YELLOW, 11, (20, 14, 120)), 220, AH - 110, 1 + .35 * (1 - ease((d2 + 1) / 4)), 1, -5)
        return rahmen(im, i, hp_am(i, hg, 1), hp_am(i, hs, 1), t, kam, *energie)
    return n, draw, {f"h{h}": v for h, v in m.items()}


def chroma_a(im, s):
    o = im.copy()
    for c, z in ((2, 1 + s), (0, 1 - s)):
        o[..., c] = cv2.warpAffine(im[..., c], cv2.getRotationMatrix2D((W / 2, AH / 2), 0, z), (W, AH), borderMode=cv2.BORDER_REFLECT_101)
    return o


# ---------- Szene 3: Konter und K.O. ----------
def finale():
    tl, m = ablauf([(275, 292, .42), (292, 300, .8), (300, 12), (300, 316, 1.), (316, 322, .5), (322, 9), (322, 331, .55), (331, 333, .25), (333, 16),
                    (333, 345, .2), (345, 366, .95), (366, 384, .36)])
    n = len(tl)
    weg, unten = at(tl[m[333] + 16:], 345) + m[333] + 16, at(tl, 365)
    hg, hs = [(m[300], .28)], [(m[322], .24), (m[333], .5)]
    kam = [(m[300] / FPS, 50), (m[322] / FPS, 40), (m[333] / FPS, 90), ((m[333] + 16) / FPS, 60), (unten / FPS, 26)]
    orte = {300: (600, 420), 322: (790, 350), 333: (610, 640)}

    def draw(i):
        t, pos = i / FPS, tl[i]
        nah = next((h for h in (333, 322, 300) if i >= m[h]), None)
        d = i - m[nah] if nah else 99
        x0 = float(np.interp(pos, (275, 300, 316, 333, 350, 384), (150, 90, 20, 20, 40, 60)))
        z, cx, cy = 1.02, .5, .5
        if nah and d < 30:
            z += (.2 if nah == 333 else .1) * np.exp(-d / 9)
        if nah == 333 and i < weg + 10:
            z += .12 * (1 - ease((i - weg) / 10))
            cx, cy = .45, .62
        og, os_ = hp_am(i, hg, .32), hp_am(i, hs, .68)
        sg = 1. if i > 20 and i < m[333] + 1 else 0. if nah == 333 else .85
        roh = legen(quelle(pos), x0, z, cx, cy).astype(np.float32)
        im = film(roh)
        al = legen(maske(pos), x0, z, cx, cy).astype(np.float32) / 255 if pos <= 347 else None
        tu = None
        if nah is None:                                                    # Anstarren mit Aura
            g, s = kater(roh, al)
            v = ease(i / 12)
            im = im * (1 - .62 * v * (1 - al))[..., None]
            im = aura(im, g, t, GOLD, (225, 250, 255), v, 1)
            im = aura(im, s, t + 3, VIO, (255, 215, 245), v, 2)
            im = mix(im, INK, strahlen(W / 2, AH * .55, 40 + i // 3, 80, 600, 800, .03) * .8 * v)
            im = wort(im, i - 7, "FINISH HIM!", 130, 140, (70, 70, 255), (10, 6, 14), 40, rot=-3)
        else:
            x, y = punkt(*orte[nah], x0, z, cx, cy)
            c = VIO if nah == 300 else GOLD
            dauer = 10 if nah == 333 else 6
            if d < dauer and nah != 322:
                return rahmen(impact(roh, al, d if nah == 300 else d * 6 // 10, x, y, nah), i, og, os_, t, kam, sg, .5)
            e = d - dauer if nah != 322 else d
            if nah == 333 and i < weg:                                     # K.O. steht hinter den Katern
                u = i - m[333] - dauer
                f = 1 - ease((i - weg + 8) / 8)
                S = strahlen(x, y, 70 + i // 4, 46, 40, 60, .07)
                bg = mix(np.full_like(im, 0) + np.array((24, 10, 120), np.float32), (30, 40, 235), S)
                bg = bg * (1 - .35 * (np.hypot(np.mgrid[0:AH, 0:W][1] - x, np.mgrid[0:AH, 0:W][0] - y) / 1200).clip(0, 1))[..., None]
                hint = im * (1 - f) + bg * f
                hint = stamp(hint, label("K.O.", 430, YELLOW, 30, INK), W / 2 + 40, 270, (1 + 1.3 * (1 - ease((u + 1) / 5))) * (1 + .0012 * u), f, -6)
                rand = np.clip(blur(al, 5) * 2.4, 0, 1)
                hint = mix(hint, (235, 250, 255), rand * f)
                im = hint * (1 - al[..., None]) + np.clip(im * 1.1, 0, 255) * al[..., None]
            elif e < 16:
                im = mix(im, INK, strahlen(x, y, nah + i // 2, 90, 420, 640, .035) * (1 - e / 16) * .85)
            im = treffer(im, e, x, y, c, nah != 322 or True, nah)
            im = sichel(im, e, x, y, 480, 200 if nah == 300 else 15, c, 9)
            if e < 8:
                im = chroma_a(im, .014 * (1 - e / 8))
            if nah == 300:
                im = laut(im, d - 5, "バキッ!!", 640, 150, 180, 8, (255, 190, 245), 22)
            if nah == 322:
                im = wort(im, d - 1, "COUNTER!", 150, 170, (255, 255, 255), (150, 70, 0), 24)
            if nah == 333:
                im = laut(im, d - dauer - 4, "ドォォン!!", 610, AH - 130, 150, 6, (70, 225, 255), 34)
        if i >= unten:
            u = i - unten
            im = im * (1 - .25 * ease(u / 8))
            im = wort(im, u - 5, "SOFA OWNER", 88, 104, (255, 255, 255), (120, 60, 0), rot=-2)
            im = wort(im, u - 10, "WINS", 212, 160, rot=-2)
            tu = f"CONTINUE? {max(1, 3 - max(0, u - 4) // 15)}"
        return rahmen(im, i, og, os_, t, kam, sg, .5, tu, ease((i - m[333]) / 20) if nah == 333 else 0.)
    return n, draw, dict(finish=7, h300=m[300], h322=m[322], h333=m[333], ko=m[333] + 10, los=weg, unten=unten)


SCENES = dict(battle_1=auftritt, battle_2=kampf, battle_3=finale)
