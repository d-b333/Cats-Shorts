"""Automatische Kontrolle eines fertigen Reels: python cats.py check PLAN.json

Misst Aufbau, Tempo, Ton und Bildausschnitt am gerenderten Video und legt einen Kontrollbogen aller Standbilder ab.
Findet nur Messbares. Ob es lustig ist, muss ein Mensch entscheiden.
"""
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

# Zielwerte: (Grenze, Text). Aendern, sobald eigene Zahlen aus YouTube Studio etwas anderes zeigen.
# Herkunft der Werte: STRATEGIE.md. Es sind Zielwerte aus einer kleinen Stichprobe, keine Gesetze.
MAX_LEN, MAX_STILL, MAX_HOLD, MAX_SILENCE = 30.0, 0.20, 1.2, 0.30
FIRST_CLIP, NEXT_CLIP, MAX_SFX, BUZZ_OVER = 5.0, 6.0, 3, 6.0     # Cliplaengen ohne Standbilder
MAX_UP = 2.0                                 # staerkste Vergroesserung der Quelle samt Zoom
MAX_VOICE, MAX_VOICE_HOLD = 0.20, 2.5        # Anteil der Erzaehlstimme, Standbild mit Erzaehler


def cats():
    m = sys.modules["__main__"]                  # cats.py laeuft als Hauptprogramm
    if hasattr(m, "timeline"):
        return m
    import cats as c
    return c


def db(x):
    return 20 * np.log10(np.sqrt((np.asarray(x) ** 2).mean()) + 1e-6) if len(x) else -120.0


def band(x, sr):
    """Nur 300 bis 4000 Hz: dort liegen Sprache und die meisten Pointen."""
    f = np.fft.rfft(x)
    q = np.fft.rfftfreq(len(x), 1 / sr)
    f[(q < 300) | (q > 4000)] = 0
    return np.fft.irfft(f, len(x))


def content(src, c, grab):
    """Linker und rechter Rand des scharfen Bildinhalts. Compilations fuellen die Seiten oft mit unscharfen Balken."""
    E = []
    for t in np.linspace(c["start"], c["end"] - 0.1, 4):
        g = np.asarray(grab(src, float(t)).convert("L")).astype(np.float32)
        E.append(np.abs(np.diff(g, axis=0)).mean(0))
    e = cv2.blur(np.median(E, 0).reshape(1, -1), (5, 1))[0]
    on = np.flatnonzero(e > 0.25 * np.median(e[len(e) * 2 // 5:len(e) * 3 // 5]))
    return (int(on[0]), int(on[-1]) + 1) if len(on) else (0, len(e))


def sounds(clip, log, k):
    """Abgeschnittene und verdeckte Sounds eines Clips."""
    lib, out, sr, n = k.sound_list(), [], k.SR, round(log["length"] * k.SR)
    tracks = []
    for s in log["sounds"]:
        full = k.load_sound(s["sound"], s["speed"]).mean(1) if s["kind"] != "voice" else np.zeros(0, np.float32)
        x, p, m = np.zeros(n, np.float32), round((s["t"] - log["start"]) * sr), round(s["len"] * sr)
        p = max(0, p)
        y = full[:m] * 10 ** ((s.get("gain", 0) - (9 if s["kind"] == "music" else 0)) / 20)
        y = y[:n - p]
        x[p:p + len(y)] = y
        tracks.append((s, x, p, len(y), full))
    for i, (s, x, p, m, full) in enumerate(tracks):
        if s["kind"] != "sfx" or m < sr // 10:
            continue
        peak = max(db(full[a:a + 2400]) for a in range(0, max(1, len(full) - 2400), 1200))
        rest = full[m:m + sr // 5]
        if lib[s["sound"]].get("speech") and len(rest) > sr // 20 and db(rest) > peak - 12:
            out.append(f"{s['t'] + s['len']:.2f} s: '{s['sound']}' endet mitten im Klang ({db(rest) - peak:+.0f} dB zur Spitze), letztes Wort anhoeren")
        if s["sound"] == "vine-boom":            # Bass, wird auch unter Sprache wahrgenommen
            continue
        w = sr * 3 // 10                         # lauteste 0,3 s gegen alles andere, was dort laeuft
        own = band(x[p:p + m], sr)
        a = max(range(0, max(1, m - w), sr // 50), key=lambda a: float((own[a:a + w] ** 2).sum()))
        other = sum(y for j, (_, y, *_) in enumerate(tracks) if j != i) if len(tracks) > 1 else x * 0
        o = band(other[p:p + m], sr)[a:a + w]
        if db(own[a:a + w]) - db(o) < -3:
            out.append(f"{s['t'] + a / sr:.2f} s: '{s['sound']}' geht unter anderen Sounds unter ({db(own[a:a + w]) - db(o):+.0f} dB)")
    return out


def analyse(plan_file):
    k = cats()
    f = Path(plan_file).resolve()
    plan, name = json.loads(f.read_text(encoding="utf-8")), f.stem
    video, logf = k.ROOT / "output" / f"{name}.mp4", k.ROOT / "output" / f"{name}.log.json"
    if not video.exists() or not logf.exists():
        sys.exit(f"{name}: erst rendern")
    log = json.loads(logf.read_text(encoding="utf-8"))
    bad, val, total = [], {}, log["length"]
    k.prepare(plan, f.parent)
    TL = [k.timeline(c) for c in plan["clips"]]
    if [round(len(t) / k.FPS, 2) for t in TL] != [c["length"] for c in log["clips"]]:
        bad.append("Der Plan wurde nach dem Rendern geaendert, das Video ist veraltet")

    # Aufbau
    still = sum(sum(x[1] is not None for x in t) for t in TL) / k.FPS
    cards = sum(k.CARD / k.FPS for c in plan["clips"] if not c.get("ask") and c.get("card") is not False)
    val["Laenge"], val["Standbilder"], val["Karten"] = f"{total:.1f} s", f"{still / total:.0%}", f"{cards / total:.0%}"
    if total > MAX_LEN:
        bad.append(f"Laenge {total:.1f} s, Ziel hoechstens {MAX_LEN:.0f} s")
    if still / total > MAX_STILL:
        bad.append(f"{still / total:.0%} der Laufzeit sind Standbilder, Ziel hoechstens {MAX_STILL:.0%}")
    for c, l in zip(plan["clips"], log["clips"]):
        for z in c.get("freeze", []):
            top = MAX_VOICE_HOLD if z.get("say") else MAX_HOLD
            if z.get("len", 1.1) > top:
                bad.append(f"{l['title']}: Standbild {z.get('len', 1.1):.1f} s, Ziel hoechstens {top} s")

    moving = [sum(x[1] is None for x in t) / k.FPS for t in TL]
    long = [f"{l['title']} {m:.1f} s" for i, (l, m) in enumerate(zip(log["clips"], moving)) if m > (NEXT_CLIP if i else FIRST_CLIP)]
    if long:
        bad.append(f"Lange Clips (Ziel: erster {FIRST_CLIP:.0f} s, danach {NEXT_CLIP:.0f} s): " + ", ".join(long))
    many = [f"{l['title']} {n}" for l in log["clips"] if (n := sum(s["kind"] == "sfx" for s in l["sounds"])) > MAX_SFX]
    if many:
        bad.append(f"Viele Effekte in einem Clip (Ziel hoechstens {MAX_SFX}): " + ", ".join(many))
    said = [s["len"] for l in log["clips"] for s in l["sounds"] if s["kind"] == "voice"]
    val["Erzaehler"] = f"{len(said)} Saetze, {sum(said) / total:.0%} der Laufzeit"
    if sum(said) / total > MAX_VOICE:
        bad.append(f"Erzaehler spricht {sum(said) / total:.0%} der Laufzeit, Ziel hoechstens {MAX_VOICE:.0%}")
    if any(c.get("say") for c in plan["clips"]):
        bad.append("Erzaehler spricht ueber laufendem Bild. Besser als 'say' in einem Highlight-Standbild (freeze)")

    # Bewegung im fertigen Bild
    cap, prev, mv = cv2.VideoCapture(str(video)), None, []
    while True:
        ok, im = cap.read()
        if not ok:
            break
        g = cv2.cvtColor(cv2.resize(im[k.BAR:], (108, 166), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY).astype(np.float32)
        mv.append(0.0 if prev is None else float(np.abs(g - prev).mean()))
        prev = g
    mv = np.array(mv)
    val["Bewegung 1. Sekunde"] = f"{mv[1:30].mean():.1f} (ganzes Reel {np.median(mv):.1f})"
    go = next((i / k.FPS for i in range(1, len(mv) - 5) if mv[i:i + 5].mean() > 1.5), None)
    val["Erste deutliche Bewegung"] = "keine" if go is None else f"{go:.1f} s"
    if go is None or go > 1.0:
        bad.append("In der ersten Sekunde bewegt sich kaum etwas")

    # Uebergangseffekt der Quelle am Clipende: letzte Bilder stehen, obwohl der Clip sich sonst bewegt
    for l, tl in zip(log["clips"], TL):
        a, e = round(l["start"] * k.FPS), round((l["start"] + l["length"]) * k.FPS)
        if tl[-1][1] is None and mv[e - 3:e].max() < 0.3 < np.median(mv[a + 1:e - 5]) / 3:
            bad.append(f"{l['title']}: die letzten Bilder stehen still, vermutlich der Uebergang der Quelle. Frueher enden")

    # Ton
    x = k.decode_audio(video).mean(1)
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(video), "-vn", "-af", "loudnorm=print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    j = json.loads(r[r.rindex("{"):r.rindex("}") + 1])
    val["Lautheit"], val["Spitze"] = f"{j['input_i']} LUFS", f"{j['input_tp']} dBTP"
    if abs(float(j["input_i"]) - k.OUT_LUFS) > 1.5 or float(j["input_tp"]) > -1:
        bad.append(f"Lautheit {j['input_i']} LUFS, Spitze {j['input_tp']} dBTP")
    over = []                                    # wie weit der Buzzer ueber dem Clip davor liegt
    for c, l in zip(plan["clips"], log["clips"]):
        if "ask" not in l and c.get("card") is not False:
            a, b = round(l["start"] * k.SR), round((l["start"] + l["length"]) * k.SR)
            over.append(db(x[b:b + k.CARD * k.Q]) - db(x[a:b]))
    if over:
        val["Buzzer ueber Clip"] = f"{np.median(over):+.0f} dB"
        if np.median(over) < BUZZ_OVER:
            bad.append(f"Buzzer nur {np.median(over):+.0f} dB lauter als die Clips, Ziel {BUZZ_OVER:+.0f} dB: Feld 'buzz' im Plan oder Effekte leiser")
    h, run, quiet = k.SR // 50, 0, []
    for i in range(0, len(x) + h, h):
        if i < len(x) and db(x[i:i + h]) < -50:
            run += 1
            continue
        if run * 0.02 >= MAX_SILENCE:
            quiet.append(f"{i / k.SR - run * 0.02:.1f} bis {i / k.SR:.1f} s")
        run = 0
    if quiet:
        bad.append("Stille bei " + ", ".join(quiet))
    for c, l in zip(plan["clips"], log["clips"]):
        bad += sounds(c, l, k)

    # Bildausschnitt gegen die unscharfen Balken der Quelle
    for c, l in zip(plan["clips"], log["clips"]):
        if c.get("fit") == "blur" or not c.get("crop") or not (f.parent / c["src"]).exists():
            continue
        a, b = content(f.parent / c["src"], c, k.grab)
        xs, cw = [x for _, x in c.get("pan", [])] or [c["crop"][0]], c["crop"][2]
        if min(xs) < a - 2 or max(xs) + cw > b + 2:
            bad.append(f"{l['title']}: Ausschnitt x {min(xs)} bis {max(xs) + cw}, scharfes Bild nur {a} bis {b}")

    # Schaerfe: wie stark die Quelle vergroessert wird, 1,0 waere echtes 1080p
    val["Vergroesserung"] = ""
    for c, l in zip(plan["clips"], log["clips"]):
        src = f.parent / c["src"]
        if not src.exists():
            continue
        vw, vh = k.video_size(src)
        cw, ch = c.get("crop", [0, 0, vw, vh])[2:]
        ar = cw / ch / (k.AW / k.AH)
        cover = c.get("fit") == "cover" or (c.get("fit") != "blur" and 0.93 < ar < 1.07)
        u = (max if cover else min)(k.AW / cw, k.AH / ch)
        z = max([z.get("zoom", 1.5) for z in c.get("freeze", [])], default=1)
        val["Vergroesserung"] += f"{'' if l is log['clips'][0] else ', '}{u:.2f}x" + (f" (Standbild {u * z:.2f}x)" if z > 1 else "")
        if vh < 1080 and vw < 1080 or u * z > MAX_UP:
            bad.append(f"{l['title']}: Quelle {vw}x{vh} wird bis {u * z:.1f}-fach vergroessert, wirkt weich. Bessere Quelle suchen oder weniger Zoom")

    # Kontrollbogen: Anfang, erstes und letztes Bild jedes Clips, jedes Standbild kurz vor dem Ende, Fragekarte
    want = [(0.0, "Start"), (1.0, "1 s")]
    for t, l in zip(TL, log["clips"]):
        ends = [i for i in range(len(t)) if t[i][1] is not None and (i + 1 == len(t) or t[i + 1][1] != t[i][1])]
        want += [(l["start"] + i / k.FPS, f"Standbild {l['start'] + i / k.FPS:.1f} s") for i in ends]
        want += [(l["start"], f"Anfang {l['start']:.1f} s")] if l["start"] else []
        if len(t) - 1 not in ends:
            want.append((l["start"] + (len(t) - 1) / k.FPS, f"Ende {l['start'] + l['length']:.1f} s"))
        if "ask" in l:
            want.append((l["ask"]["start"] + l["ask"]["length"] / 2, "Frage"))
    tiles = []
    for t, text in sorted(want):
        cap.set(cv2.CAP_PROP_POS_FRAMES, round(t * k.FPS))
        ok, im = cap.read()
        if ok:
            im = cv2.resize(im, (270, 480), interpolation=cv2.INTER_AREA)
            for col, th in (((0, 0, 0), 5), ((0, 255, 255), 1)):
                cv2.putText(im, text, (6, 470), cv2.FONT_HERSHEY_SIMPLEX, 0.6, col, th, cv2.LINE_AA)
            tiles.append(im)
    tiles += [np.zeros_like(tiles[0])] * (-len(tiles) % 6)
    sheet = k.ROOT / "output" / f"{name}_kontrolle.jpg"
    cv2.imencode(".jpg", np.vstack([np.hstack(tiles[i:i + 6]) for i in range(0, len(tiles), 6)]))[1].tofile(str(sheet))
    return name, val, bad, sheet


def cmd_check(a):
    n = 0
    for p in a.plans:
        name, val, bad, sheet = analyse(p)
        print(f"\n{name}\n  " + " | ".join(f"{x}: {y}" for x, y in val.items()))
        print("\n".join(f"  PRUEFEN: {b}" for b in bad) or "  Keine Auffaelligkeiten")
        print(f"  Kontrollbogen: {sheet}")
        n += len(bad)
    print(f"\n{n} Hinweise. Den Kontrollbogen immer ansehen: Ist das Tier samt Kopf in jedem Standbild ganz im Bild?")


def register(sub):
    p = sub.add_parser("check")
    p.add_argument("plans", nargs="+")
    p.set_defaults(f=cmd_check)
