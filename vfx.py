"""Spiel-Effekte fuer Katzen-Shorts: Lebensbalken, Trefferzahlen, K.o., Neonschrift hinter der Katze, Boss-Auftritt.

Jede Szene wird aus Zwischenbildern (RIFE, Faktor 4) in Zeitlupe und Normaltempo zusammengesetzt und als fertiger
Clip in Flaechengroesse (1080x1660) gespeichert. Der Plan benutzt ihn dann wie jeden anderen Clip.
Aufruf: python vfx.py <szenen.py> <ausgabeordner> [szene] [--bild 1.2]   (--bild speichert nur ein Kontrollbild)
"""
import functools, importlib.util, os, subprocess, sys
import cv2, numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1660, 30
FONT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", "Rubik-Black.ttf")
YELLOW, RED, DARK = (40, 214, 255), (48, 40, 236), (16, 12, 12)          # BGR


def blur(x, s):                                  # grosse Radien ueber eine Verkleinerung, sonst zu langsam
    k = max(1, int(s / 4))
    y = cv2.resize(x, None, fx=1 / k, fy=1 / k, interpolation=cv2.INTER_AREA)
    return cv2.resize(cv2.GaussianBlur(y, (0, 0), s / k), x.shape[1::-1])


def mix(im, color, a):
    a = a[..., None]
    return im * (1 - a) + np.asarray(color, np.float32) * a


def ease(u):
    u = float(np.clip(u, 0, 1))
    return u * u * (3 - 2 * u)


# ---------- Zeit ----------
def timeline(segments, fps):
    """[(von, bis, tempo)] in Quellbildern -> Quellposition je Ausgabebild"""
    out = []
    for a, b, v in segments:
        n = max(1, round((b - a) / fps / v * FPS))
        out += list(a + (b - a) * np.arange(n) / n)
    return out


def at(tl, pos):
    """Ausgabebild, in dem die Quellposition erreicht ist"""
    return next((i for i, p in enumerate(tl) if p >= pos - 1e-6), len(tl) - 1)


class Frames:
    """Zwischenbilder eines Ordners. first = Quellbild, das zu Datei 1 gehoert.
    keep = Quellbilder ohne Doppelbilder, falls die Quelle auf eine hoehere Bildrate aufgefuellt wurde."""
    def __init__(s, folder, first, factor=4, keep=None):
        s.f = sorted(os.path.join(folder, x) for x in os.listdir(folder))
        s.first, s.k, s.keep = first, factor, None
        if keep:                                 # Bewegung gleichmaessig auf die echten Bilder verteilen
            g = [i for i in range(len(keep)) if i == 0 or keep[i] - keep[i - 1] == 1 and (i < 2 or keep[i - 1] - keep[i - 2] > 1) or i == len(keep) - 1]
            s.keep = [keep[i] for i in g], g

    def __call__(s, pos):
        u = np.interp(pos, *s.keep) if s.keep else pos - s.first
        return s.load(int(np.clip(round(u * s.k), 0, len(s.f) - 1)))

    @functools.lru_cache(3)
    def load(s, i):
        return cv2.imread(s.f[i])


def view(im, x, y, w):
    """Ausschnitt mit Breite w im Flaechenformat, auf Zielgroesse, leicht geschaerft"""
    k = W / w
    M = np.float32([[k, 0, -x * k], [0, k, -y * k]])
    o = cv2.warpAffine(im, M, (W, H), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE)
    return cv2.addWeighted(o, 1.3, cv2.GaussianBlur(o, (0, 0), 1.6), -.3, 0).astype(np.float32)


# ---------- Kamera ----------
def shake(t, hit, amp=26, dur=.36):
    u = (t - hit) / dur
    if u < 0 or u > 1:
        return 0, 0, 0, 1
    e = (1 - u) ** 2
    return amp * e * np.sin(38 * (t - hit) + .4), amp * .8 * e * np.cos(31 * (t - hit)), .9 * e * np.sin(27 * (t - hit)), 1.03 + .05 * e


def camera(im, t, hits, amp=26, sub=5):
    """Abklingendes Ruckeln, ueber die Belichtungszeit gemittelt: echte Bewegungsunschaerfe"""
    def p(u):
        return next((shake(u, h, a) for h, a in reversed(hits) if h <= u <= h + .36), (0, 0, 0, 1))
    P = [p(t + j / sub * .5 / FPS) for j in range(sub)]
    if all(q == (0, 0, 0, 1) for q in P):
        return im
    acc = np.zeros_like(im)
    for dx, dy, r, z in P:
        M = cv2.getRotationMatrix2D((W / 2, H / 2), r, z)
        M[:, 2] += dx, dy
        acc += cv2.warpAffine(im, M, (W, H), borderMode=cv2.BORDER_REFLECT_101)
    return acc / sub


def chroma(im, s):
    o = im.copy()
    for c, z in ((2, 1 + s), (0, 1 - s)):
        o[..., c] = cv2.warpAffine(im[..., c], cv2.getRotationMatrix2D((W / 2, H / 2), 0, z), (W, H), borderMode=cv2.BORDER_REFLECT_101)
    return o


# ---------- Grafik ----------
@functools.lru_cache(400)
def label(text, size, fill, stroke=0, edge=(0, 0, 0), spacing=0):
    """Schrift als (Bild, Deckung), BGR"""
    f = ImageFont.truetype(FONT, size)
    w = int(sum(f.getlength(c) + spacing for c in text)) + 2 * stroke + 20
    h = int(size * 1.3) + 2 * stroke
    im = Image.new("RGBA", (w, h), (*edge[::-1], 0))
    for st in ((stroke, 0) if stroke else (0,)):
        x = 10 + stroke
        for c in text:
            ImageDraw.Draw(im).text((x, h / 2), c, font=f, fill=(*(edge if st else fill)[::-1], 255), stroke_width=st, anchor="lm")
            x += f.getlength(c) + spacing
    a = np.asarray(im).astype(np.float32)
    rgb = a[..., 2::-1].copy()
    if size >= 200 and fill == YELLOW:           # grosse Schlagzeilen: Verlauf von Gelb nach Orange
        g = np.clip((np.arange(h) / h - .3) / .45, 0, 1)[:, None]
        rgb[..., 1] = np.where(rgb[..., 2] > 200, rgb[..., 1] - 95 * g, rgb[..., 1])
    return rgb, a[..., 3] / 255


def stamp(im, lab, cx, cy, scale=1., alpha=1., rot=0.):
    """Grafik mittig auf (cx, cy)"""
    rgb, a = lab
    h, w = a.shape
    M = cv2.getRotationMatrix2D((w / 2, h / 2), rot, scale)
    M[:, 2] += cx - w / 2, cy - h / 2
    A = cv2.warpAffine(a, M, (im.shape[1], im.shape[0]), flags=cv2.INTER_LINEAR) * alpha
    C = cv2.warpAffine(rgb, M, (im.shape[1], im.shape[0]), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return im * (1 - A[..., None]) + C * A[..., None]


def quad(im, x0, y0, x1, y1, color, alpha=1., slant=14):
    """Schraeges Feld mit weichen Kanten"""
    a = np.zeros(im.shape[:2], np.uint8)
    p = np.array([[x0 + slant, y0], [x1 + slant, y0], [x1, y1], [x0, y1]], np.float32)
    cv2.fillConvexPoly(a, np.round(p * 16).astype(np.int32), 255, cv2.LINE_AA, 4)
    y, Y = max(0, int(y0) - 2), int(y1) + 3
    im[y:Y] = mix(im[y:Y], color, a[y:Y].astype(np.float32) / 255 * alpha)
    return im


def healthbar(im, name, hp, trail, y=46, color=RED, jolt=0, slots=0):
    """Lebensbalken wie im Pruegelspiel. trail laeuft dem Wert hinterher und zeigt den Schaden."""
    x0, x1, h = 60, W - 74, 50
    lab = label(name, 58, (255, 255, 255), 7)
    im = stamp(im, lab, x0 + lab[1].shape[1] / 2 - 8 + jolt, y + 34)
    y += 78
    im = quad(im, x0 - 9 + jolt, y - 9, x1 + 9 + jolt, y + h + 9, DARK, .88, 18)
    im = quad(im, x0 + jolt, y, x1 + jolt, y + h, (60, 52, 52), 1)
    for v, c in ((trail, (190, 235, 255)), (hp, color)):
        if v > .004:
            im = quad(im, x0 + jolt, y, x0 + (x1 - x0) * v + jolt, y + h, c, 1)
    if hp > .004:
        im = quad(im, x0 + 9 + jolt, y + 6, x0 + (x1 - x0) * hp + jolt, y + 16, (255, 255, 255), .28, 3)
    for i in range(1, slots):
        x = x0 + (x1 - x0) * i / slots + jolt
        im = quad(im, x - 4, y, x + 4, y + h, DARK, 1)
    return im


def hp_at(i, hits, losses, lag=7, fade=9):
    """Wert und nachlaufender Wert zum Ausgabebild i"""
    hp = 1 - sum(l for h, l in zip(hits, losses) if i >= h)
    tr = 1 - sum(l * ease((i - h - lag) / fade) for h, l in zip(hits, losses))
    return max(0, hp), max(0, tr)


def damage(im, i, hit, text, x, y, big=False):
    """Schadenszahl springt am Treffer auf und steigt"""
    n, life = i - hit, 20 if big else 10
    if not 0 <= n < life:
        return im
    s = (1.5 - .5 * ease(n / 3)) * (1.25 if big else 1)
    x = float(np.clip(x, 170, W - (270 if big else 190)))
    return stamp(im, label(text, 120, YELLOW, 11), x, y - 9 * n, s, 1 - ease((n - life + 4) / 4), 6)


def spark(im, i, hit, x, y, r=150):
    """Kurzer Strahlenkranz am Treffpunkt"""
    n = i - hit
    if not 0 <= n < 5:
        return im
    a, u = np.zeros((H, W), np.uint8), (n + 1) / 5
    for j in range(9):
        w = j * 2 * np.pi / 9 + hit
        d = np.array([np.cos(w), np.sin(w)])
        q = np.array([-d[1], d[0]]) * 13 * (1 - u)
        m = np.array([x, y])
        cv2.fillConvexPoly(a, np.round(np.array([m + d * r * u * .6 + q, m + d * r * (.5 + .8 * u), m + d * r * u * .6 - q]) * 16).astype(np.int32), 255, cv2.LINE_AA, 4)
    return mix(im, YELLOW, a.astype(np.float32) / 255 * .95)


def ko(im, i, start, y=900, text="K.O."):
    """Schriftzug knallt in drei Bildern auf seine Groesse"""
    n = i - start
    if n < 0:
        return im
    im = im * (1 - .35 * ease(n / 4))
    return stamp(im, label(text, 400, YELLOW, 26, (20, 14, 120)), W / 2, y, 1 + .7 * (1 - ease((n + 1) / 4)), 1, -6)


def save(path, frames):
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-vf", "scale=out_color_matrix=bt709:out_range=tv:flags=lanczos+accurate_rnd,format=yuv420p", "-c:v", "libx264", "-preset", "fast",
                          "-crf", "9", "-g", "15", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", path], stdin=subprocess.PIPE)
    for f in frames:
        p.stdin.write(np.clip(f, 0, 255).astype(np.uint8).tobytes())
    p.stdin.close()
    if p.wait():
        sys.exit("ffmpeg konnte den Clip nicht schreiben")


def main():
    spec = importlib.util.spec_from_file_location("szenen", sys.argv[1])
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    out, only = sys.argv[2], next((x for x in sys.argv[3:4] if not x.startswith("--")), None)
    os.makedirs(out, exist_ok=True)
    for name, make in m.SCENES.items():
        if only and name != only:
            continue
        n, draw, marks = make()
        print(name, f"{n / FPS:.2f} s", {k: round(v / FPS, 2) for k, v in marks.items()}, flush=True)
        if "--bild" in sys.argv:
            for t in sys.argv[sys.argv.index("--bild") + 1].split(","):
                cv2.imwrite(os.path.join(out, f"{name}_{t}.jpg"), np.clip(draw(min(n - 1, round(float(t) * FPS))), 0, 255).astype(np.uint8))
        else:
            save(os.path.join(out, name + ".mp4"), (draw(i) for i in range(n)))


if __name__ == "__main__":
    main()
