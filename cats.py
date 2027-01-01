"""Katzen-Shorts: Clip mit Ueberschrift -> Buzzer-Karte -> naechster Clip, mit Meme-Sounds.

  python cats.py sounds ORDNER        Sounds aus ORDNER nach sounds/ kopieren (Liste: sounds.json)
  python cats.py sheet VIDEO|ORDNER   Bildbogen mit Zeitangaben, um lustige Momente zu finden
  python cats.py render PLAN.json     Short rendern (1080x1920, 30 fps)
  python cats.py thumb PLAN.json      Thumbnail ohne neues Rendern bauen (1080x1920, JPG)
  python cats.py check PLAN.json      fertiges Reel automatisch kontrollieren, mit Bildbogen
  python cats.py upload PLAN.json     auf YouTube hochladen (Standard: privat, vorher einmal upload-login)
  python cats.py sound-search | sound-get | sound-add | sound-list    neue Sounds holen, Sperren ansehen
  python cats.py clip-search | clip-get | clip-add                    Clips suchen und laden

Aufbau von PLAN.json: siehe README.md. Alle Zeiten sind Sekunden im Quellvideo.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

import check
import sources
import upload

ROOT = Path(__file__).resolve().parent
W, H, FPS, SR = 1080, 1920, 30, 48000
BAR = 260                      # schwarzer Balken mit Ueberschrift
AW, AH = W, H - BAR            # Flaeche fuer den Clip
SAY_Y = 1340                   # Hoehe des Erzaehltexts, ueber Titel und Kanalname der Shorts-Ansicht
SAY_IN, SAY_OUT = 0.3, 0.12     # Pause vor und nach dem Satz im Standbild
CARD = 20                      # Buzzer-Karte: 0,67 s
Q = SR // FPS                  # Audio-Samples pro Bild
CLIP_LUFS, OUT_LUFS = -21.0, -14.0
SFX_DB = -12.0                 # lautestes 50-ms-Fenster jedes Sounds
DUCK = 0.4                     # Clipton unter einem Soundeffekt
SHARP = 0.35                   # Nachschaerfen nach dem Vergroessern, 0 = aus
SWS = "flags=lanczos+accurate_rnd+full_chroma_int"      # genaue Farbumrechnung statt der schnellen
ENC = ["-c:v", "libx264", "-preset", "slow", "-crf", "15", "-vf", f"scale=out_color_matrix=bt709:out_range=tv:{SWS},format=yuv420p",
       "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]   # ohne Kennzeichnung raten Player die Farben
VIDEO = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}


def run(args, **k):
    return subprocess.run(["ffmpeg", "-y", "-hide_banner", *map(str, args)], stdin=subprocess.DEVNULL, check=True, **k)


# ---------------------------------------------------------------- Sounds

def sound_list():
    return json.loads((ROOT / "sounds.json").read_text(encoding="utf-8"))


def decode_audio(path, start=0.0, dur=None):
    r = run(["-loglevel", "error", "-ss", start, *(["-t", dur] if dur else []), "-i", path, "-vn", "-ac", 2, "-ar", SR,
             "-f", "f32le", "-"], capture_output=True).stdout
    return np.frombuffer(r, np.float32).reshape(-1, 2).copy()


def window_rms(x, n):
    m = (x ** 2).mean(1)
    c = np.concatenate([[0], np.cumsum(m)])
    n = min(n, len(m))
    return np.sqrt(np.maximum(c[n:] - c[:-n], 0) / n)


_cache = {}


def load_sound(name, speed=1.0):
    """Sound ohne Stille am Anfang, auf einheitliche Lautheit gebracht."""
    if (name, speed) in _cache:
        return _cache[name, speed]
    lib = sound_list()
    if name not in lib:
        sys.exit(f"Sound '{name}' steht nicht in sounds.json. Vorhanden: {', '.join(sorted(lib))}")
    s = lib[name]
    f = ROOT / "sounds" / s["file"]
    if not f.exists():
        sys.exit(f"{f} fehlt. Erst ausfuehren: python cats.py sounds ORDNER")
    x = decode_audio(f, s.get("start", 0), s.get("dur"))
    if speed != 1:                               # schneller = hoeher, wie bei Memes ueblich
        x = faster(x, speed)
    if (x.mean(1) ** 2).mean() < 0.4 * (x ** 2).mean():     # Kanaele loeschen sich auf Mono-Handys aus: nur einen nehmen
        x = np.repeat(x[:, [int((x[:, 1] ** 2).sum() > (x[:, 0] ** 2).sum())]], 2, 1)
    _cache[name, speed] = x = level(x, s.get("gain", 0))
    return x


def level(x, gain=0):
    """Stille am Rand abschneiden, auf einheitliche Lautheit bringen, weich ausblenden."""
    on = np.flatnonzero(np.abs(x).max(1) > 0.05 * np.abs(x).max())
    x = x[max(0, on[0] - 48):on[-1] + 2400].copy()
    x *= 10 ** ((SFX_DB + gain) / 20) / window_rms(x, SR // 20).max()
    k = min(480, len(x))
    x[-k:] *= np.linspace(1, 0, k)[:, None]
    return x


def narrate(texts):
    """Saetze mit der lokalen Erzaehlstimme (stimme.py) sprechen. Ergebnisse werden in sounds/ gemerkt. Liefert {Text: Datei}."""
    d = ROOT / "sounds"
    conf = d / "erzaehler.json"
    if not conf.exists():
        sys.exit("Erzaehlstimme ist nicht eingerichtet (README, Abschnitt Erzaehler). Oder eigene Aufnahme angeben: file")
    v = json.loads(conf.read_text(encoding="utf-8"))
    ref = d / v["ref"]
    key = hashlib.sha1(ref.read_bytes() + v["model"].encode()).hexdigest()
    files = {x: d / f"voice_{hashlib.sha1(f'{key}|{x}'.encode()).hexdigest()[:12]}.wav" for x in texts}
    jobs = [{"text": x, "out": str(f)} for x, f in files.items() if not f.exists()]
    if jobs:
        print(f"Erzaehlstimme spricht {len(jobs)} Saetze, das kann je Satz bis zu einer Minute dauern", flush=True)
        todo = d / "voice_jobs.json"
        todo.write_text(json.dumps(dict(model=str((d / v["model"]).resolve()), ref=str(ref), ref_text=v["ref_text"], jobs=jobs)), encoding="utf-8")
        r = subprocess.run([str(d / v["python"]), str(ROOT / "stimme.py"), str(todo)], stdin=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
        todo.unlink()
        if r.returncode or not all(f.exists() for f in files.values()):
            sys.exit(f"Erzaehlstimme fehlgeschlagen: {r.stderr[-500:]}")
    return files


def speak(text, rate=0):
    """Ein Satz der Erzaehlstimme. rate: je Stufe 5 % schneller oder langsamer, die Tonhoehe bleibt."""
    f = narrate([text])[text]
    if not rate:
        return decode_audio(f)
    r = run(["-loglevel", "error", "-i", f, "-af", f"atempo={min(2, max(0.5, 1 + rate * 0.05)):.2f}", "-ac", 2, "-ar", SR, "-f", "f32le", "-"], capture_output=True).stdout
    return np.frombuffer(r, np.float32).reshape(-1, 2).copy()


def spoken(plan):
    """Alle Saetze, die das Modell fuer diesen Plan sprechen muss."""
    out = [v["text"] for c in plan["clips"] for v in c.get("say", []) + [f["say"] for f in c.get("freeze", []) if f.get("say")] if not v.get("file")]
    for c in plan["clips"]:
        if c.get("ask") and not c["ask"].get("file"):
            out += ask_lines(c["ask"])
    return list(dict.fromkeys(out))


def faster(x, speed):
    """Schneller und damit hoeher abspielen, wie bei Memes ueblich."""
    i = np.arange(0, len(x) - 1, speed)
    return np.stack([np.interp(i, np.arange(len(x)), x[:, c]) for c in (0, 1)], 1).astype(np.float32)


def voice(v, base):
    """Ein Satz des Erzaehlers: Erzaehlstimme oder eigene Aufnahme (file), mit pitch als Figurenstimme."""
    x = decode_audio(base / v["file"]) if v.get("file") else speak(v["text"], v.get("rate", 0))
    if v.get("pitch", 1) != 1:
        x = faster(x, v["pitch"])
    return level(x, v.get("gain", 0) + 2)


def prepare(plan, base):
    """Ein Standbild mit Erzaehler dauert so lange wie sein Satz, mit kurzer Pause davor und danach."""
    for c in plan["clips"]:
        for f in c.get("freeze", []):
            if f.get("say"):
                f["len"] = round(SAY_IN + len(voice(f["say"], base)) / SR + SAY_OUT, 3)


# ---------------------------------------------------------------- Texte (mit farbigen Emojis)

EMOJI = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF][\uFE0F\u200D\U0001F3FB-\U0001F3FF]*")


def font(files, size):
    dirs = [ROOT / "fonts", Path("C:/Windows/Fonts"), Path.home() / "AppData/Local/Microsoft/Windows/Fonts"]
    for f in files:
        for d in dirs:
            if (d / f).exists():
                return ImageFont.truetype(str(d / f), size)
    sys.exit(f"Keine dieser Schriften gefunden: {', '.join(files)}")


def runs(text):
    out, p = [], 0
    for m in EMOJI.finditer(text):
        if m.start() > p:
            out.append((text[p:m.start()], False))
        out.append((m.group(), True))
        p = m.end()
    if p < len(text):
        out.append((text[p:], False))
    return out


def text_image(text, w, h, size, max_lines, margin=60):
    """Weisser Text, zentriert, auf Schwarz. Wird kleiner, bis er passt."""
    im = Image.new("RGB", (w, h), "black")
    d = ImageDraw.Draw(im)
    while True:
        f = font(["Rubik-Bold.ttf", "Poppins-Bold.ttf", "arialbd.ttf"], size)
        e = font(["seguiemj.ttf"], int(size * 0.95))

        def width(s):
            return sum(d.textlength(t, font=e if em else f) for t, em in runs(s))
        lines, words = [], text.split()
        for n in range(1, max_lines + 1):
            if n == 1:
                best = [text]
            else:                                # Umbruch mit moeglichst gleich langen Zeilen
                best = min(([" ".join(words[:i]), " ".join(words[i:])] for i in range(1, len(words))),
                           key=lambda c: max(map(width, c)), default=[text])
            if max(map(width, best)) <= w - 2 * margin and len(best) * size * 1.2 <= h:
                lines = best
                break
        if lines or size < 30:
            lines = lines or [text]
            break
        size -= 2
    y = h / 2 - (len(lines) - 1) * size * 0.6
    for s in lines:
        x = (w - width(s)) / 2
        for t, em in runs(s):
            if em:                               # Emoji auf die Mitte der Grossbuchstaben setzen
                b, c = d.textbbox((0, 0), t, font=e, anchor="ls"), d.textbbox((0, 0), "H", font=f, anchor="lm")
                d.text((x, y + (c[1] + c[3]) / 2 - (b[1] + b[3]) / 2), t, font=e, anchor="ls", embedded_color=True)
            else:
                d.text((x, y), t, font=f, fill="white", anchor="lm")
            x += d.textlength(t, font=e if em else f)
        y += size * 1.2
    return cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR)


# ---------------------------------------------------------------- Clip

def video_size(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height:stream_side_data=rotation", "-of", "json", str(path)],
                       capture_output=True, text=True, check=True).stdout
    s = json.loads(r)["streams"][0]
    w, h = s["width"], s["height"]
    rot = next((int(x["rotation"]) for x in s.get("side_data_list", []) if "rotation" in x), 0)
    return (h, w) if rot % 180 else (w, h)


def to_rgb(path):
    """ffmpeg-Filter fuer richtige Farben. Ohne Kennzeichnung gilt fuer HD-Video bt709, ffmpeg naehme sonst bt601."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=color_space,height", "-of", "json", str(path)],
                       capture_output=True, text=True, check=True).stdout
    s = json.loads(r)["streams"][0]
    hd = s.get("color_space", "unknown") == "unknown" and s["height"] >= 720
    return f",scale={'in_color_matrix=bt709:' if hd else ''}{SWS}"


def has_audio(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0",
                        str(path)], capture_output=True, text=True, check=True)
    return bool(r.stdout.strip())


def timeline(c):
    """Liste der Ausgabebilder: (Quellbild, Freeze-Nummer oder None, Fortschritt 0..1)."""
    s = c["start"]
    n = round((c["end"] - s) * FPS)
    cut = set()
    for a, b in c.get("cut", []):
        cut |= set(range(round((a - s) * FPS), round((b - s) * FPS)))
    fr = {round((f["t"] - s) * FPS): i for i, f in enumerate(c.get("freeze", []))}
    for k, i in fr.items():
        if not 0 <= k < n or k in cut:
            sys.exit(f"{c['title']}: Freeze bei {c['freeze'][i]['t']} s liegt ausserhalb des Ausschnitts")
    out = []
    for k in range(n):
        if k in cut:
            continue
        if k in fr:
            m = round(c["freeze"][fr[k]].get("len", 1.1) * FPS)
            out += [(k, fr[k], j / m) for j in range(m)]
        out.append((k, None, 0.0))
    if len(out) > 1 and out[-1][1] is None and out[-2][1] is not None:
        out.pop()                                # endet der Clip mit einem Standbild, nicht noch kurz zurueckzoomen
    return out


def sharpen(im):
    return cv2.addWeighted(im, 1 + SHARP, cv2.GaussianBlur(im, (0, 0), 1.6), -SHARP, 0) if SHARP else im


def fit(fr, cover):
    """Clip einpassen. Liefert Bild und Lage des Clips darin (x, y, w, h)."""
    h, w = fr.shape[:2]
    k = max(AW / w, AH / h)
    big = cv2.resize(fr, (max(AW, round(w * k)), max(AH, round(h * k))), interpolation=cv2.INTER_LANCZOS4 if cover else cv2.INTER_LINEAR)
    ox, oy = (big.shape[1] - AW) // 2, (big.shape[0] - AH) // 2
    bg = big[oy:oy + AH, ox:ox + AW]
    if cover:
        return sharpen(bg) if k > 1 else bg, (-ox, -oy, big.shape[1], big.shape[0])
    s = cv2.GaussianBlur(cv2.resize(bg, (AW // 12, AH // 12), interpolation=cv2.INTER_AREA), (0, 0), 3)
    bg = (cv2.resize(s, (AW, AH), interpolation=cv2.INTER_LINEAR) * 0.7).astype(np.uint8)
    k = min(AW / w, AH / h)
    fg = cv2.resize(fr, (round(w * k), round(h * k)), interpolation=cv2.INTER_LANCZOS4 if k > 1 else cv2.INTER_AREA)
    fg = sharpen(fg) if k > 1 else fg
    x, y = (AW - fg.shape[1]) // 2, (AH - fg.shape[0]) // 2
    bg[y:y + fg.shape[0], x:x + fg.shape[1]] = fg
    return bg, (x, y, fg.shape[1], fg.shape[0])


def move(im, box, zoom, focus, dx=0.0, dy=0.0):
    """Zoom auf einen Punkt (Anteile des Clips) und Verschiebung, ohne schwarze Raender."""
    fx, fy = box[0] + focus[0] * box[2], box[1] + focus[1] * box[3]
    tx = np.clip(AW / 2 - fx * zoom, AW - AW * zoom, 0) if zoom > 1 else 0
    ty = np.clip(AH / 2 - fy * zoom, AH - AH * zoom, 0) if zoom > 1 else 0
    M = np.float32([[zoom, 0, tx + dx], [0, zoom, ty + dy]])
    return cv2.warpAffine(im, M, (AW, AH), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)


def clip_frames(c, base, tl):
    src = base / c["src"]
    vw, vh = video_size(src)
    x, y, w, h = c.get("crop", [0, 0, vw, vh])
    w, h = w // 2 * 2, h // 2 * 2
    ar = (w / h) / (AW / AH)
    cover = c.get("fit") == "cover" or (c.get("fit") != "blur" and 0.93 < ar < 1.07)
    n = tl[-1][0] + 1
    for (t0, x0), (t1, x1) in reversed(list(zip([(c["start"], c["pan"][0][1])] + c["pan"], c["pan"] + [(1e6, c["pan"][-1][1])])) if c.get("pan") else []):
        v = f"{x0}+({x1 - x0})*(t-{t0 - c['start']:.3f})/{max(t1 - t0, 0.001):.3f}"       # Ausschnitt wandert mit dem Tier
        x = v if t1 == 1e6 else f"if(lt(t,{t1 - c['start']:.3f}),{v},{x})"
    p = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", str(c["start"]), "-i", str(src), "-an", "-vf",
                          f"fps={FPS},crop={w}:{h}:'{x}':{y},eq=gamma={float(c.get('bright', 1))}{to_rgb(src)}", "-frames:v", str(n), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                         stdout=subprocess.PIPE, stdin=subprocess.DEVNULL)
    title = text_image(c["title"], W, BAR, 76, 2)
    rng = np.random.default_rng(7)
    cur, im, box = -1, None, None
    for k, fz, u in tl:
        while cur < k:
            b = p.stdout.read(w * h * 3)
            cur += 1
            if len(b) == w * h * 3:
                raw, im = np.frombuffer(b, np.uint8).reshape(h, w, 3), None
            elif cur == 0:
                sys.exit(f"{src}: kein Bild bei {c['start']} s")
        if im is None:
            im, box = fit(raw, cover)
        a = im
        if fz is not None:
            f = c["freeze"][fz]
            z1 = f.get("zoom", 1.5)
            z = 1 + (z1 - 1) * (min(1, u * 6) * 0.8 + u * 0.2)       # schneller Ruck, dann langsam weiter
            r = 14 * max(0, 1 - u * 3)
            if f.get("spot"):                    # Spotlight: alles ausser dem Kreis dunkel und fast grau
                sx, sy, sr = f["spot"]
                yy, xx = np.ogrid[:AH, :AW]
                d = np.hypot(xx - box[0] - sx * box[2], yy - box[1] - sy * box[3]) / (sr * box[2])
                m = (np.clip((d - 1) / 0.12, 0, 1) * min(1, u * 8))[..., None]
                dark = (a * 0.3 + a.mean(2, keepdims=True) * 0.7) * 0.32
                a = (a * (1 - m) + dark * m).astype(np.uint8)
            a = move(a, box, z, f.get("focus", [0.5, 0.5]), *(rng.uniform(-r, r, 2)))
        else:
            t = c["start"] + k / FPS
            for s0, s1 in c.get("shake", []):
                if s0 <= t < s1:
                    a = move(im, box, 1.06, [0.5, 0.5], *rng.uniform(-22, 22, 2))
            for q in c.get("punch", []):         # kurzer Zoom-Ruck auf einen Treffer, federt in 0,25 s zurueck
                v = (t - q["t"]) / 0.25
                if -0.001 <= v < 1:
                    a = move(a, box, 1 + (q.get("zoom", 1.07) - 1) * (1 - v) ** 2, q.get("focus", [0.5, 0.5]))
        yield np.concatenate([title, a])
    p.stdout.close()
    p.wait()


def measure(path_args, extra=""):
    r = run([*path_args, "-vn", "-af", extra + "loudnorm=print_format=json", "-f", "null", "-"], capture_output=True, text=True,
            encoding="utf-8", errors="replace").stderr
    v = json.loads(r[r.rindex("{"):r.rindex("}") + 1])["input_i"]
    return float(v)


def put(dst, x, pos, g=1.0):
    a, b = max(0, pos), min(len(dst), pos + len(x))
    if b > a:
        dst[a:b] += x[a - pos:b - pos] * g


def clip_audio(c, base, tl, warn):
    """Clipton (abgesenkt unter Sounds) plus Sounds. Liefert Ton und Liste der Einsaetze."""
    N = len(tl) * Q
    own, sfx, music, talk = (np.zeros((N, 2), np.float32) for _ in range(4))
    src = base / c["src"]
    if c.get("audio", 0) is not None and has_audio(src):
        dur = c["end"] - c["start"]
        x = decode_audio(src, c["start"], dur)
        i = measure(["-ss", c["start"], "-t", dur, "-i", src])
        if i > -50:                              # fast stumme Clips nicht hochziehen, das rauscht nur
            x *= 10 ** ((min(20.0, CLIP_LUFS - i) + c.get("audio", 0)) / 20)
            j = 0
            while j < len(tl):                   # zusammenhaengende Bildfolgen am Stueck kopieren
                if tl[j][1] is not None:
                    j += 1
                    continue
                e = j
                while e + 1 < len(tl) and tl[e + 1][1] is None and tl[e + 1][0] == tl[e][0] + 1:
                    e += 1
                s = x[tl[j][0] * Q:(tl[e][0] + 1) * Q].copy()
                k = min(240, len(s) // 2)
                if k:
                    s[:k] *= np.linspace(0, 1, k)[:, None]
                    s[-k:] *= np.linspace(1, 0, k)[:, None]
                put(own, s, j * Q)
                j = e + 1
    first = {}
    for j, (k, fz, _) in enumerate(tl):
        if fz is None:
            first.setdefault(k, j)
    keys = sorted(first)

    def at(t):
        k = (t - c["start"]) * FPS
        i = int(np.searchsorted(keys, round(k)))
        if k < -0.5 or i >= len(keys):
            warn.append(f"{c['title']}: Sound bei {t} s liegt ausserhalb des Ausschnitts")
            return None
        return first[keys[i]] / FPS
    ev, lines = [], []
    for i, f in enumerate(c.get("freeze", [])):
        t = next(j for j, x in enumerate(tl) if x[1] == i) / FPS
        for s in f.get("sfx", [] if f.get("say") else [{"s": "vine-boom"}]):
            ev.append((t + s.get("dt", 0), s, "sfx"))
        if f.get("say"):
            lines.append((t + SAY_IN, f["say"]))
    for s in c.get("sfx", []):
        t = at(s["t"])
        if t is not None:
            ev.append((t + s.get("dt", 0), s, "sfx"))
    for s in c.get("music", []):
        t = at(s["t"])
        if t is not None:
            ev.append((t, s, "music"))
    env, used = np.ones(N, np.float32), []
    under = np.ones(N, np.float32)               # Soundeffekte unter der Erzaehlstimme leiser
    lines += [(t, v) for v in c.get("say", []) if (t := at(v["t"])) is not None]
    for t, v in lines:
        x, p = voice(v, base), round((t + v.get("dt", 0)) * SR)
        if p + len(x) > N + SR // 20:
            warn.append(f"{c['title']}: Der Satz '{v['text']}' ist {(p + len(x) - N) / SR:.1f} s zu lang fuer den Clip")
        put(talk, x, p)
        env[max(0, p - 960):p + len(x)] = DUCK
        under[max(0, p - 960):p + len(x)] = 0.45
        used.append(dict(t=round(p / SR, 2), sound=v.get("show", v["text"]), kind="voice", y=v.get("y", SAY_Y), len=round(min(len(x), N - p) / SR, 2)))
    for t, s, kind in sorted(ev, key=lambda e: e[0]):
        x = load_sound(s["s"], s.get("speed", 1.0))
        if "len" in s:
            x = x[:round(s["len"] * SR)].copy()
            k = min(2400, len(x))
            x[-k:] *= np.linspace(1, 0, k)[:, None]
        p = round(t * SR)
        if kind == "sfx":
            put(sfx, x, p, 10 ** (s.get("gain", 0) / 20))
            env[max(0, p - 960):p + len(x)] = DUCK
        else:
            put(music, x, p, 10 ** ((s.get("gain", 0) - 9) / 20))
        used.append(dict(t=round(t, 2), sound=s["s"], speed=s.get("speed", 1.0), kind=kind, gain=s.get("gain", 0), len=round(min(len(x), N - p) / SR, 2)))
    k = np.hanning(2402)[1:-1]
    env, under = (np.convolve(np.pad(e, 1200, mode="edge"), k / k.sum(), "same")[1200:1200 + N] for e in (env, under))
    mix = (own + music) * env[:, None] + sfx * under[:, None] + talk
    mix[-240:] *= np.linspace(1, 0, 240)[:, None]
    return mix.astype(np.float32), used


# ---------------------------------------------------------------- Thumbnail

def grab(src, t):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", str(t), "-i", str(src), "-frames:v", "1", "-f", "image2pipe",
                        "-c:v", "png", "-"], stdin=subprocess.DEVNULL, capture_output=True)
    im = cv2.imdecode(np.frombuffer(r.stdout, np.uint8), cv2.IMREAD_COLOR) if r.stdout else None
    if im is None:
        sys.exit(f"{src}: kein Bild bei {t} s")
    return Image.fromarray(cv2.cvtColor(im, cv2.COLOR_BGR2RGB))


def thumb_text(im, text, pos, color, width=W - 130):
    """Grosse Schlagzeile mit dickem Rand, jede Zeile (Umbruch mit |) so breit wie moeglich."""
    d, rows = ImageDraw.Draw(im), []
    for line in (x.strip() for x in text.upper().split("|")):
        size = 330
        while True:
            f, e = font(["Rubik-Black.ttf", "Rubik-Bold.ttf", "ariblk.ttf", "arialbd.ttf"], size), font(["seguiemj.ttf"], int(size * 0.9))
            w = sum(d.textlength(t, font=e if em else f) for t, em in runs(line))
            if w <= width or size <= 60:
                break
            size -= 6
        rows.append((line, size, f, e, w))
    full = sum(r[1] for r in rows)
    y = 130 if pos == "top" else H - 330 - full      # unten liegen bei YouTube Aufrufzahl und Titel
    for line, size, f, e, w in rows:
        for layer in ("rand", "text"):
            x = (W - w) / 2
            for t, em in runs(line):
                if em and layer == "text":
                    b, c = d.textbbox((0, 0), t, font=e, anchor="ls"), d.textbbox((0, 0), "H", font=f, anchor="lm")
                    d.text((x, y + size / 2 + (c[1] + c[3]) / 2 - (b[1] + b[3]) / 2), t, font=e, anchor="ls", embedded_color=True)
                elif not em and layer == "rand":
                    d.text((x, y + size / 2 + size * 0.03), t, font=f, fill="black", anchor="lm", stroke_width=round(size * 0.09), stroke_fill="black")
                elif not em:
                    d.text((x, y + size / 2), t, font=f, fill=color, anchor="lm")
                x += d.textlength(t, font=e if em else f)
        y += size


def captions(used):
    """Text zur Erzaehlstimme in kurzen Stuecken: Liste (Anfang, Ende, oberste Zeile, Farbe, Deckkraft) in Sekunden seit Clipbeginn."""
    out = []
    for u in used:
        if u["kind"] != "voice":
            continue
        parts, line = [], []
        for word in u["sound"].split():          # hoechstens 3 Woerter oder 16 Zeichen, nach Satzzeichen neu
            if line and (len(line) == 3 or len(" ".join(line + [word])) > 16 or line[-1][-1] in ".,!?"):
                parts.append(" ".join(line))
                line = []
            line.append(word)
        parts.append(" ".join(line))
        full, t = sum(len(p) + 2 for p in parts), u["t"]
        for p in parts:
            e = t + u["len"] * (len(p) + 2) / full
            lay = Image.new("RGBA", (W, H))
            d, size = ImageDraw.Draw(lay), 120
            f = font(["Rubik-Black.ttf", "Rubik-Bold.ttf", "ariblk.ttf", "arialbd.ttf"], size)
            while d.textlength(p.upper(), font=f) > 800 and size > 50:       # rechts liegen die Knoepfe
                size -= 4
                f = font(["Rubik-Black.ttf", "Rubik-Bold.ttf", "ariblk.ttf", "arialbd.ttf"], size)
            d.text((W / 2, SAY_Y), p.upper(), font=f, fill="white", anchor="mm", stroke_width=round(size * 0.1), stroke_fill="black")
            a = np.asarray(lay)[SAY_Y - 90:SAY_Y + 90].astype(np.float32)
            out.append((t, e, u["y"] - 90, a[..., 2::-1], a[..., 3:] / 255))
            t = e
    return out


def thumb_marks(im, arrow, circle):
    """Roter Pfeil [x0, y0, x1, y1] und Kreis [x, y, Radius] in Anteilen des Bildes, mit weissem Rand."""
    if not arrow and not circle:
        return im
    k = 2                                        # doppelt gross zeichnen, dann verkleinern: glatte Kanten
    lay = Image.new("RGBA", (W * k, H * k))
    d = ImageDraw.Draw(lay)
    for col, g in (("white", 12), ("#FF1E1E", 0)):
        if circle:
            x, y, r = circle[0] * W, circle[1] * H, circle[2] * W
            d.ellipse([(x - r - g) * k, (y - r - g) * k, (x + r + g) * k, (y + r + g) * k], outline=col, width=(22 + 2 * g) * k)
        if arrow:
            a, b = np.array(arrow[:2]) * (W, H), np.array(arrow[2:]) * (W, H)
            u = (b - a) / max(1e-6, np.hypot(*(b - a)))
            n = np.array([-u[1], u[0]])
            tip, tail, neck = b + u * g * 2, a - u * g, b - u * (130 + g)
            pts = [tail + n * (26 + g), neck + n * (26 + g), neck + n * (85 + g * 1.8), tip, neck - n * (85 + g * 1.8), neck - n * (26 + g), tail - n * (26 + g)]
            d.polygon([tuple(p * k) for p in pts], fill=col)
    lay = lay.resize((W, H), Image.LANCZOS)
    im.paste(lay, (0, 0), lay)
    return im


def portrait(im, c, view, fz):
    """Hochkant-Ausschnitt 1080x1920. view = [Mitte x, Mitte y, Hoehe] in Pixeln des Quellvideos, sonst nach dem Standbild fz."""
    x, y, w, h = c.get("crop", [0, 0, *im.size])
    if view:
        cx, cy, vh = view
    else:
        fx, fy = fz.get("focus", [0.5, 0.5])
        cx, cy, vh = x + fx * w, y + fy * h, h / max(1.0, min(1.4, fz.get("zoom", 1)))
    vh = min(vh, h, w * H / W)
    vw = vh * W / H
    x0, y0 = np.clip(cx - vw / 2, x, x + w - vw), np.clip(cy - vh / 2, y, y + h - vh)
    return im.resize((W, H), Image.LANCZOS, box=(x0, y0, x0 + vw, y0 + vh))


def ask_panels(panels, clips, base):
    """Kandidaten nebeneinander mit Nummer: panels = [{"clip": 1, "t": Sekunde, "view": [Mitte x, Mitte y, Hoehe], "w": Breitenanteil}, ...]."""
    im, top, bottom = Image.new("RGB", (W, H)), 330, 1270
    d, f = ImageDraw.Draw(im), font(["Rubik-Black.ttf", "Rubik-Bold.ttf", "ariblk.ttf", "arialbd.ttf"], 230)
    edge = np.cumsum([0] + [q.get("w", 1) for q in panels])
    for k, q in enumerate(panels):
        c = clips[q["clip"] - 1]
        x0, x1 = (round(W * e / edge[-1]) for e in edge[k:k + 2])
        cx, cy, vh = q["view"]
        x, y, w, h = c["crop"]
        vh = min(vh, h, w * (bottom - top) / (x1 - x0))
        vw = vh * (x1 - x0) / (bottom - top)
        a, b = np.clip(cx - vw / 2, x, x + w - vw), np.clip(cy - vh / 2, y, y + h - vh)
        im.paste(grab(base / c["src"], q["t"]).resize((x1 - x0, bottom - top), Image.LANCZOS, box=(a, b, a + vw, b + vh)), (x0, top))
        if k:
            d.rectangle((x0 - 5, top, x0 + 4, bottom), fill="white")
        d.text((min((x0 + x1) / 2, W - 230), bottom - 130), str(q["clip"]), font=f, fill="white", anchor="mm", stroke_width=20, stroke_fill="black")
    return im


def ask_lines(p):
    """Was bei der Frage gesprochen wird: say oder die Texte ohne Emojis."""
    said = [re.sub(r"\s+", " ", EMOJI.sub("", x).replace("|", " ")).strip() for x in (p["text"], p.get("cta", ""))]
    return [x for x in p.get("say", said) if x]


def ask_card(p, clips, i, base):
    """Gesprochene Frage an die Zuschauer, ersetzt die Buzzer-Karte nach Clip i. Liefert (Ton, Bilder)."""
    if not p.get("text"):
        sys.exit("ask.text fehlt im Plan")
    said = ask_lines(p)
    if p.get("file"):                            # eigene Aufnahme, der zweite Text kommt nach der Haelfte
        voice = [level(decode_audio(base / p["file"]), p.get("gain", 0))]
        second = len(voice[0]) // 2
    else:
        voice = [level(speak(x, p.get("rate", 0)), p.get("gain", 0)) for x in said]
        second = len(voice[0]) + SR // 12
    lead, gap = SR // 12, SR // 12
    n = -(-(lead + sum(map(len, voice)) + gap * len(voice)) // Q)
    x, at = np.zeros((n * Q, 2), np.float32), lead
    for v in voice:
        put(x, v, at)
        at += len(v) + gap
    c = clips[p.get("clip", i + 1) - 1]
    if p.get("panels"):                          # alle Kandidaten zeigen, Aufforderung von Anfang an
        second = -lead
    im = ask_panels(p["panels"], clips, base) if p.get("panels") else portrait(grab(base / c["src"], p.get("t", c["end"] - 0.1)), c, p.get("view"), {})
    bg = cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR) * p.get("dim", 1 if p.get("panels") else 0.65)
    layers = []
    for txt, pos, col in ((p["text"], "top", "#FFE600"), (p.get("cta", ""), "bottom", "white")):
        lay = Image.new("RGBA", (W, H))
        if txt:
            thumb_text(lay, txt, pos, col, W - (300 if p.get("panels") else 130))      # rechts liegen die Knoepfe
        a = np.asarray(lay).astype(np.float32)
        layers.append((a[..., 2::-1], a[..., 3:] / 255))

    def frames():
        for k in range(n):
            z = 1 + (0.04 if p.get("panels") else 0.10) * k / n                 # langsam heranfahren, damit es nicht wie eine Pause wirkt
            f = cv2.warpAffine(bg, np.float32([[z, 0, W / 2 * (1 - z)], [0, z, H / 2 * (1 - z)]]), (W, H), borderMode=cv2.BORDER_REPLICATE)
            for j, (rgb, al) in enumerate(layers):
                if j == 0 or k * Q >= lead + second:
                    f = f * (1 - al) + rgb * al
            yield np.clip(f, 0, 255).astype(np.uint8)
    return x, frames, n, " ".join(said)


def make_thumb(plan, base, name):
    """Thumbnail aus dem Feld 'thumb'. Ohne Angaben: erstes Standbild des ersten Clips mit dem Kartentext."""
    p = plan.get("thumb") or {}
    c = plan["clips"][p.get("clip", 1) - 1]
    fz = (c.get("freeze") or [{}])[0]
    t = p.get("t", fz.get("t", (c["start"] + c["end"]) / 2))
    im = grab(base / p.get("src", c["src"]), t)         # eigenes Bild, z. B. ohne eingeblendete Anzeige
    im = portrait(im, c, p.get("view"), fz)
    g = float(p.get("bright", c.get("bright", 1)))
    im = im.point([round(255 * (i / 255) ** (1 / g)) for i in range(256)] * 3)
    im = ImageEnhance.Color(ImageEnhance.Contrast(im).enhance(1.12)).enhance(1.3).filter(ImageFilter.UnsharpMask(4, 90, 2))
    yy, xx = np.mgrid[-1:1:H * 1j, -1:1:W * 1j]
    v = np.clip(1.12 - 0.35 * (xx ** 2 + yy ** 2), 0.5, 1)[..., None]      # Ecken abdunkeln
    im = thumb_marks(Image.fromarray((np.asarray(im) * v).astype(np.uint8)), p.get("arrow"), p.get("circle"))
    thumb_text(im, p.get("text", plan["card"].replace(" ", "|", 1)), p.get("pos", "top"), p.get("color", "#FFE600"))
    o = ROOT / "output" / f"{name}_thumbnail.jpg"
    o.parent.mkdir(exist_ok=True)
    im.save(o, quality=95, subsampling=0)
    return o


# ---------------------------------------------------------------- Befehle

def cmd_thumb(a):
    for f in (Path(x).resolve() for x in a.plans):
        print("Thumbnail:", make_thumb(json.loads(f.read_text(encoding="utf-8")), f.parent, f.stem))



def cmd_render(a):
    plan_file = Path(a.plan).resolve()
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    base, name = plan_file.parent, plan_file.stem
    out = ROOT / "output"
    out.mkdir(exist_ok=True)
    clips, warn = plan["clips"], []
    err = sources.variety(plan, name)
    if err:
        print("Zu wenig Abwechslung bei den Sounds:", *err, sep="\n  - ")
        if not a.force:
            sys.exit("Nicht gerendert. Plan aendern (python cats.py sound-list) oder mit --force trotzdem rendern.")
    err = sources.check_post(plan)
    if err:
        print("Begleittext und Tags sind nicht in Ordnung:", *err, sep="\n  - ")
        if not a.force:
            sys.exit("Nicht gerendert. Feld 'post' im Plan ergaenzen (siehe README) oder mit --force trotzdem rendern.")
    for c in clips:
        if not (base / c["src"]).exists():
            sys.exit(f"Quellvideo fehlt: {base / c['src']}")
    lines = spoken(plan)
    if lines:
        narrate(lines)                           # alle auf einmal, das Modell laedt nur einmal
    prepare(plan, base)
    T = [timeline(c) for c in clips]
    parts, log, pos, asks = [], [], 0, {}
    buzz = load_sound("buzzer")
    for i, (c, tl) in enumerate(zip(clips, T)):
        x, used = clip_audio(c, base, tl, warn)
        log.append(dict(title=c["title"], start=round(pos / FPS, 2), length=round(len(tl) / FPS, 2), sounds=[
            dict(u, t=round(u["t"] + pos / FPS, 2)) for u in used]))
        if c.get("ask"):
            y, frames, n, said = ask_card(c["ask"], clips, i, base)
            asks[i] = frames
            parts += [x, y]
            pos += len(tl)
            log[-1]["ask"] = dict(start=round(pos / FPS, 2), length=round(n / FPS, 2), said=said)
            pos += n
            continue
        if c.get("card") is False:               # ohne Buzzer-Karte, z. B. damit das Reel auf der Pointe endet
            parts.append(x)
            pos += len(tl)
            continue
        card = np.zeros((CARD * Q, 2), np.float32)
        put(card, buzz, 0, 10 ** (plan.get("buzz", 0) / 20))
        card[-960:] *= np.linspace(1, 0, 960)[:, None]
        parts += [x, card]
        pos += len(tl) + CARD
    mix = np.concatenate(parts)
    raw = out / f"{name}.f32"
    raw.write_bytes(mix.tobytes())
    inp = ["-f", "f32le", "-ar", SR, "-ac", 2, "-i", raw]
    gain = OUT_LUFS - measure(inp)
    dst = out / f"{name}.mp4"
    enc = subprocess.Popen(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", *map(str, inp), "-map", "0:v", "-map", "1:a", *ENC,
                            "-af", f"volume={gain:.2f}dB,aresample=192000,alimiter=limit=0.75:level=false,aresample={SR}",
                            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(dst)], stdin=subprocess.PIPE)
    card = text_image(plan["card"], W, H, 180, 1, margin=30).tobytes()
    for i, (c, tl) in enumerate(zip(clips, T)):
        caps = captions([dict(u, t=u["t"] - log[i]["start"]) for u in log[i]["sounds"]])
        for j, f in enumerate(clip_frames(c, base, tl)):
            for t0, t1, y, rgb, al in caps:
                if t0 <= j / FPS < t1:
                    f[y:y + 180] = f[y:y + 180] * (1 - al) + rgb * al
            enc.stdin.write(f.tobytes())
        for f in asks[i]() if i in asks else ():
            enc.stdin.write(f.tobytes())
        for _ in range(0 if i in asks or c.get("card") is False else CARD):
            enc.stdin.write(card)
        print("Clip fertig:", c["title"].encode("ascii", "ignore").decode(), flush=True)
    enc.stdin.close()
    if enc.wait():
        sys.exit("ffmpeg konnte das Video nicht schreiben")
    raw.unlink()
    if not a.probe:                              # Probelauf: Sounds nicht sperren, keine Texte schreiben
        sources.remember(plan, name)
    print("Thumbnail:", make_thumb(plan, base, name))
    missing = sources.credits_text(plan, base)[1] if err or a.probe else sources.write_post(plan, base, name)[1]
    warn += [f"Keine Quelle hinterlegt fuer {m}" for m in missing]
    (out / f"{name}.log.json").write_text(json.dumps(dict(length=round(pos / FPS, 2), clips=log), ensure_ascii=False, indent=1), encoding="utf-8")
    for w in warn:
        print("WARNUNG:", w.encode("ascii", "ignore").decode())
    print(f"Fertig: {dst} ({pos / FPS:.1f} s, {sum(len(c['sounds']) for c in log)} Sounds)")


def cmd_sheet(a):
    p = Path(a.path)
    files = sorted(f for f in p.iterdir() if f.suffix.lower() in VIDEO) if p.is_dir() else [p]
    out = ROOT / "output" / "sheets"
    out.mkdir(parents=True, exist_ok=True)
    for f in files:
        cap = cv2.VideoCapture(str(f))
        fps, n = cap.get(cv2.CAP_PROP_FPS) or 30, 0
        step, tiles, nxt = 1 / a.fps, [], 0.0
        while True:
            ok, im = cap.read()
            if not ok:
                break
            if n / fps >= nxt - 1e-6:
                im = cv2.resize(im, (160, round(160 * im.shape[0] / im.shape[1])), interpolation=cv2.INTER_AREA)
                cv2.putText(im, f"{n / fps:.1f}", (4, im.shape[0] - 8), 0, 0.6, (0, 0, 0), 4)
                cv2.putText(im, f"{n / fps:.1f}", (4, im.shape[0] - 8), 0, 0.6, (0, 255, 255), 2)
                tiles.append(im)
                nxt += step
            n += 1
        for i in range(0, len(tiles), 48):
            t = tiles[i:i + 48]
            t += [np.zeros_like(t[0])] * (-len(t) % 12)
            d = out / f"{f.stem}_{i // 48 + 1:02d}.png"
            cv2.imencode(".png", np.vstack([np.hstack(t[j:j + 12]) for j in range(0, len(t), 12)]))[1].tofile(str(d))
            print(d)


def cmd_sounds(a):
    d = ROOT / "sounds"
    d.mkdir(exist_ok=True)
    miss = 0
    for f in sorted({s["file"] for s in sound_list().values()}):
        if (d / f).exists():
            continue
        q = next((Path(o) / f for o in a.folders if (Path(o) / f).exists()), None)
        if q:
            shutil.copy2(q, d / f)
        else:
            miss += 1
            print("fehlt:", f)
    print(f"{len(list(d.iterdir()))} Sounddateien in {d}, {miss} fehlen")


def main():
    for s in (sys.stdout, sys.stderr):           # Emojis in Titeln auch unter Windows ausgeben
        s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Katzen-Shorts bauen")
    sub = ap.add_subparsers(required=True)
    p = sub.add_parser("render"); p.add_argument("plan")
    p.add_argument("--force", action="store_true", help="trotz wiederholter Sounds oder fehlender Texte rendern")
    p.add_argument("--probe", action="store_true", help="nur ausprobieren: Sounds nicht sperren, keine Texte schreiben"); p.set_defaults(f=cmd_render)
    p = sub.add_parser("sheet"); p.add_argument("path"); p.add_argument("--fps", type=float, default=5); p.set_defaults(f=cmd_sheet)
    p = sub.add_parser("thumb"); p.add_argument("plans", nargs="+"); p.set_defaults(f=cmd_thumb)
    p = sub.add_parser("sounds"); p.add_argument("folders", nargs="+"); p.set_defaults(f=cmd_sounds)
    sources.register(sub)
    upload.register(sub)
    check.register(sub)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
