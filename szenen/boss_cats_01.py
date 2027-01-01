"""Szenen fuer boss_cats_01. Zwischenbilder liegen in VFX_SRC (r1 bis r4, mask2.png), siehe README."""
import json
import os
from vfx import *

D = os.environ.get("VFX_SRC", "vfx_src")


def kitten():
    """Level 1: Jeder Hieb auf den Streifen kostet ihn Leben"""
    src, fps = Frames(f"{D}/r1", 37), 25
    hits = [49, 58, 67, 79, 100, 112]
    tl = timeline([(37, 106, 1), (106, 112, .45), (112, 119, .28)], fps)
    h = [at(tl, p) for p in hits]
    loss = [.12, .12, .12, .14, .15, .35]
    spot = {49: (128, 39), 58: (120, 58), 67: (115, 47), 79: (110, 47), 100: (130, 26), 112: (140, 38)}
    px = lambda p: np.interp(p, [37, 49, 55, 64, 79, 100, 112, 119], [130, 172, 100, 50, 80, 150, 235, 235])

    def draw(i):
        p, t = tl[i], i / FPS
        im = camera(view(src(p), px(p), 0, 703), t, [(x / FPS, 9) for x in h[:-1]] + [(h[-1] / FPS, 30)])
        for q, x in zip(hits, h):
            cx, cy = [(spot[q][0] * 6.6 - 60 - px(q)) * W / 703, spot[q][1] * 6.6 * W / 703]
            last = q == 112
            im = spark(im, i, x, cx, cy, 260 if last else 150)
            im = damage(im, i, x, "-99" if last else "-9", cx - 40, cy + 120, last)
        hp, tr = hp_at(i, h, loss)
        im = healthbar(im, "STRING", hp, tr, jolt=max([10 * (1 - (i - x) / 6) * (-1) ** i for x in h if 0 <= i - x < 6] or [0]))
        return ko(im, i, h[-1] + 6, 1290)
    return len(tl), draw, dict(zip("h1 h2 h3 h4 h5 h6".split(), h), ko=h[-1] + 6)


def light():
    """Level 2: Licht aus, dahinter geht die Neonschrift an"""
    src, fps = Frames(f"{D}/r2", 4), 30
    tl = timeline([(4, 22, .5)], fps)
    off, n = len(tl), len(tl) + 50
    dark = cv2.imread(f"{D}/l2/0026.jpg")
    m = cv2.imread(f"{D}/mask2.png", 0)
    vw = 586
    a = np.clip(view(cv2.merge([m] * 3), 0, 0, vw)[..., 0] / 255, 0, 1)
    base = view(dark, 0, 0, vw)
    desk = np.zeros((H, W), np.float32)
    desk[int(H * .57):] = 1                      # Tisch verdeckt die Wand
    tm = np.zeros((H, W, 3), np.float32)
    for s, y in (("DARK", 545), ("MODE", 765)):
        tm = stamp(tm, label(s, 208, (255, 255, 255)), 338, y)
    tm = tm[..., 0] / 255 * (1 - a) * (1 - desk)
    edge = np.clip(blur(a, 7) * 2.2, 0, 1) * (1 - a)
    rim = np.clip(a - blur(a, 9), 0, 1) * 1.7
    rim *= np.clip(1.35 - np.linspace(0, 1, W) * 1.0, 0, 1)[None]          # Licht kommt von links
    neon = np.array((255, 70, 190), np.float32)
    wall = np.clip(1 - blur(desk, 12) * 1.6, 0, 1)                           # keine Lichtkante an Schrank und Boden
    rim, edge = rim * wall, edge * wall
    halo, wide = blur(tm, 16), blur(tm, 80)

    def draw(i):
        if i < off:
            return view(src(tl[i]), 0, 0, vw)
        j = i - off
        on = 0 if j < 9 else {9: .8, 10: .2, 11: .15, 12: .9, 13: .35}.get(j, 1 + .04 * np.sin(j * .9))
        im = base * .8
        im = im + neon * ((halo * .8 + wide * 1.5) * (1 - a) * on)[..., None]
        im = im + neon * (rim * .75 * on)[..., None] + neon * (edge * .10 * on)[..., None]
        im = mix(im, (255, 225, 250), tm * on)
        z = 1 + .06 * ease((j - 12) / 38)
        return cv2.warpAffine(im.astype(np.float32), cv2.getRotationMatrix2D((W * .12, H * .42), 0, z), (W, H), borderMode=cv2.BORDER_REPLICATE)
    return n, draw, dict(aus=off, neon=off + 9)


def human():
    """Level 3: Mensch gegen Katze"""
    src, fps = Frames(f"{D}/r3w", 1), 30
    hits = [35.4, 41, 47, 53, 59]
    tl = timeline([(3, 32, 1), (32, 36, .28), (36, 60, .6), (60, 73, .42)], fps)
    h = [at(tl, p) for p in hits]
    loss = [.2, .2, .2, .2, .2]
    spot = {35.4: (156, 144), 41: (147, 132), 47: (140, 124), 53: (138, 143), 59: (125, 134)}

    def draw(i):
        p, t = tl[i], i / FPS
        k = ease((p - 26) / 10)
        w, x, y = 547 - 27 * k, 110 * k, 40 + 30 * k
        im = camera(view(src(p), x, y, w), t, [(q / FPS, 22 if j in (0, 4) else 10) for j, q in enumerate(h)])
        for q, o in zip(hits, h):
            cx, cy = [(spot[q][0] * 3.315 - x) * W / w, (spot[q][1] * 3.315 + 40 - y) * W / w]
            im = spark(im, i, o, cx, cy, 190)
            im = damage(im, i, o, "-20", cx - 60, cy - 90)
        hp, tr = hp_at(i, h, loss)
        im = healthbar(im, "HUMAN", hp, tr, color=(70, 200, 60) if hp > .5 else (YELLOW if hp > .25 else RED),
                       jolt=max([12 * (1 - (i - o) / 6) * (-1) ** i for o in h if 0 <= i - o < 6] or [0]))
        return ko(im, i, h[-1] + 7, 1290)
    return len(tl), draw, dict(zip("h1 h2 h3 h4 h5".split(), h), slow=at(tl, 32), ko=h[-1] + 7)


def boss():
    """Endgegner: neun Leben laden, dann das Maul"""
    src, fps = Frames(f"{D}/r4u", 9, keep=json.load(open(f"{D}/l4keep.json"))), 25
    tl = timeline([(10, 51, .75), (51, 66, 2.5), (66, 98, 1.1), (98, 104, .6), (104, 112, .34), (112, 115, .14)], fps)
    roar = at(tl, 102)
    over = at(tl, 112)
    f0, step = 12, 4
    fade = np.clip((np.arange(H) - 330) / 150, 0, 1)[:, None, None]
    title = label("FINAL BOSS", 148, YELLOW, 14, (20, 14, 120))

    def draw(i):
        p, t = tl[i], i / FPS
        z = ease((p - 84) / 16)                  # erst beide Augen, dann fuellt das Maul die Flaeche
        w = 830 + (640 - 830) * z
        k = W / w
        x = np.interp(p, [10, 52, 58, 64, 72, 84, 100, 112], [40, 50, 70, 60, 40, 20, 10, 10])
        y = 1080 - H / k + 0
        fr = src(p).astype(np.float32)
        fr = 255 * (fr / 255) ** (1 / 1.3)       # Fell aufhellen, die Aufnahme ist sehr dunkel
        im = view(np.clip(fr, 0, 255).astype(np.uint8), x, y, w)
        top = int(max(0, -y * k))                # ueber dem Bild ist Platz fuer die Anzeige
        ramp = np.clip((np.arange(H) - top) / 170, 0, 1)[:, None, None]
        im = im * (ramp * (1 - z) + z)
        g = np.clip((im[..., 1] - 95) / 70, 0, 1) * np.clip((im[..., 1] - im[..., 0] - 22) / 30, 0, 1)
        g *= (1 - ease((p - 66) / 6)) * ease(i / 40)
        im = np.clip(im + np.array((20, 190, 235), np.float32) * (blur(g.astype(np.float32), 26) * .9)[..., None], 0, 255)   # Augen gluehen
        if i >= roar:
            n = i - roar
            u = 8 * np.sin(n * 2.1) * max(0, 1 - n / 12) ** 2        # kurzes Beben, danach ruhige Zeitlupe
            im = camera(im, t, [(roar / FPS, 40)])
            im = cv2.warpAffine(im.astype(np.float32), np.float32([[1, 0, u], [0, 1, -u * .7]]), (W, H), borderMode=cv2.BORDER_REFLECT_101)
            im = chroma(im, .007 * max(0, 1 - n / 14))
        im = im * (1 - .45 * z * np.clip(1 - np.arange(H) / 420, 0, 1)[:, None, None])
        if i >= over:                            # Spieler tot: Bild wird rot, GAME OVER
            q = ease((i - over + 1) / 5)
            g = im.mean(2, keepdims=True)
            im = im * (1 - q) + g * np.array((.22, .18, .95), np.float32) * q
            for s, y in (("GAME", 840), ("OVER", 1130)):
                im = stamp(im, label(s, 300, (255, 255, 255), 24, (16, 10, 90)), W / 2, y, 1 + .5 * (1 - q))
        full = np.clip((i - f0) // step + 1, 0, 9) / 9
        s = 1 + 1.2 * (1 - ease((i + 1) / 5))
        im = stamp(im, title, W / 2, 96, s)
        return healthbar(im, "9 LIVES", full, full, y=170, slots=9)
    return len(tl), draw, dict(voll=f0 + 8 * step, zunge=at(tl, 68), bruellen=roar, over=over)


SCENES = dict(boss_1=kitten, boss_2=light, boss_3=human, boss_4=boss)
