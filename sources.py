"""Nachschub fuer cats.py: Sound-Abwechslung, neue Sounds, Clips und Quellenangaben."""
import html
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
UA = {"User-Agent": "Mozilla/5.0 (cats-shorts)"}
MYINSTANTS = "https://www.myinstants.com"
PIXABAY = "https://pixabay.com/api/videos/"
CC = "Creative Commons Attribution license (reuse allowed)"
PAUSE = 2          # so viele Reels lang ist ein benutzter Sound gesperrt
NEW_MIN = 3        # so viele noch nie benutzte Sounds braucht jedes Reel
CORE = {"buzzer": 99, "vine-boom": 3}      # Markenzeichen: immer erlaubt, hoechstens so oft pro Reel
MAX_TAGS = 10      # so viele Tags hoechstens pro Reel
MAX_PER_REEL = 4   # jeder andere Sound hoechstens so oft pro Reel (Running Gag)


def read(p, default):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def write(p, data):
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def fetch(url, limit=5_000_000):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        sys.exit(f"Datei zu gross: {url}")
    return data


# ---------------------------------------------------------------- Abwechslung

def history():
    return read(ROOT / "sound_history.json", [])


def used_sounds(plan):
    out = []
    for c in plan["clips"]:
        out += [s["s"] for k in ("sfx", "music") for s in c.get(k, [])]
        for f in c.get("freeze", []):
            out += [s["s"] for s in f.get("sfx", [{"s": "vine-boom"}])]
    return out


def earlier(name):
    h = history()
    i = next((i for i, e in enumerate(h) if e["plan"] == name), len(h))
    return h[:i]


def variety(plan, name):
    """Liste der Verstoesse gegen die Abwechslungs-Regeln."""
    use, prev = used_sounds(plan), earlier(name)
    err = []
    for s in sorted(set(use)):
        n = CORE.get(s, MAX_PER_REEL)
        if use.count(s) > n:
            err.append(f"'{s}' kommt {use.count(s)}-mal vor, erlaubt sind {n}")
        last = [e["plan"] for e in prev[-PAUSE:] if s in e["sounds"]]
        if s not in CORE and last:
            err.append(f"'{s}' lief schon in {', '.join(last)}")
    old = {s for e in prev for s in e["sounds"]}
    new = set(use) - old - set(CORE)
    if prev and len(new) < NEW_MIN:
        err.append(f"nur {len(new)} ganz neue Sounds, noetig sind {NEW_MIN}")
    return err


def remember(plan, name):
    h = history()
    e = next((e for e in h if e["plan"] == name), None)
    if e is None:
        e = {"plan": name}
        h.append(e)
    e["sounds"] = sorted(set(used_sounds(plan)))
    write(ROOT / "sound_history.json", h)


# ---------------------------------------------------------------- Sounds

def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40]


def add_sound(data_or_file, file_name, name, use, source, gain=0.0):
    lib = read(ROOT / "sounds.json", {})
    name = slug(name)
    if name in lib:
        sys.exit(f"'{name}' gibt es schon in sounds.json, bitte mit --name anders nennen")
    d = ROOT / "sounds" / file_name
    d.parent.mkdir(exist_ok=True)
    fresh = not d.exists()
    if isinstance(data_or_file, bytes):
        if not fresh:
            sys.exit(f"{d} gibt es schon")
        d.write_bytes(data_or_file)
    elif fresh:
        shutil.copy2(data_or_file, d)
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "format=duration", "-of", "csv=p=0", str(d)],
                       capture_output=True, text=True)
    try:
        dur = float(r.stdout.strip())
    except ValueError:
        if fresh:
            d.unlink()
        sys.exit("Das ist keine lesbare Audiodatei")
    lib[name] = {"file": file_name, "gain": gain, "use": use, "source": source}
    write(ROOT / "sounds.json", lib)
    print(f"Neu: {name} ({dur:.1f} s)")


def search_myinstants(query):
    page = fetch(f"{MYINSTANTS}/en/search/?" + urllib.parse.urlencode({"name": query})).decode("utf-8", "replace")
    hits = []
    for b in re.split(r'<div class="instant">', page)[1:]:
        f, t = re.search(r"play\('/media/sounds/([^'/]+)'", b), re.search(r'class="instant-link[^>]*>([^<]+)<', b)
        if f and t:
            hits.append((f.group(1), html.unescape(t.group(1)).strip()))
    return hits


def cmd_sound_search(a):
    have = {s["file"] for s in read(ROOT / "sounds.json", {}).values()}
    hits = search_myinstants(" ".join(a.query))
    for f, t in hits[:a.n]:
        print(f"{'vorhanden' if f in have else '         '}  {f:45} {t}")
    print(f"{len(hits)} Treffer. Laden mit: python cats.py sound-get DATEINAME --use \"wofuer\"")


def cmd_sound_get(a):
    if not re.fullmatch(r"[\w.%()+-]+\.(mp3|wav|ogg)", a.file):
        sys.exit("Bitte den Dateinamen aus sound-search angeben, z. B. huh-cat-meme.mp3")
    url = f"{MYINSTANTS}/media/sounds/{urllib.parse.quote(a.file, safe='%')}"
    try:
        data = fetch(url)
    except urllib.error.HTTPError as e:
        sys.exit(f"{url}: HTTP {e.code}")
    add_sound(data, a.file, a.name or Path(a.file).stem, a.use, url)


def cmd_sound_add(a):
    p = Path(a.file)
    add_sound(p, p.name, a.name or p.stem, a.use, a.source)


def cmd_sound_list(a):
    lib, h = read(ROOT / "sounds.json", {}), history()
    block = {s for e in h[-PAUSE:] for s in e["sounds"]} - set(CORE)
    old = {s for e in h for s in e["sounds"]}
    for n, s in lib.items():
        state = "immer" if n in CORE else "gesperrt" if n in block else "frei" if n in old else "NEU"
        print(f"{state:9} {n:26} {s['use']}")
    free = [n for n in lib if n not in block and n not in CORE]
    print(f"{len(free)} Sounds fuer das naechste Reel nutzbar, davon {len([n for n in free if n not in old])} ganz neu")


# ---------------------------------------------------------------- Clips

def credit(folder, file_name, **info):
    p = folder / "credits.json"
    c = read(p, {})
    c[file_name] = info
    write(p, c)


def theme_dir(theme):
    d = ROOT / "clips" / re.sub(r'[<>:"/\\|?*]+', "", theme).strip(". ")
    d.mkdir(parents=True, exist_ok=True)
    return d


def pixabay_key():
    k = os.environ.get("PIXABAY_API_KEY")
    f = ROOT / ".env"
    if not k and f.exists():
        m = re.search(r"^PIXABAY_API_KEY=(\S+)", f.read_text(encoding="utf-8"), re.M)
        k = m and m.group(1)
    if not k:
        sys.exit("PIXABAY_API_KEY fehlt: kostenloses Pixabay-Konto anlegen und den Key in Cats-Shorts/.env eintragen")
    return k


def pixabay(query, n):
    q = urllib.parse.urlencode({"key": pixabay_key(), "q": query, "category": "animals", "safesearch": "true", "per_page": max(3, n)})
    out = []
    for h in json.loads(fetch(f"{PIXABAY}?{q}"))["hits"][:n]:
        v = next((h["videos"][k] for k in ("large", "medium", "small") if h["videos"].get(k, {}).get("url")
                  and min(h["videos"][k]["width"], h["videos"][k]["height"]) <= 1440), None)
        if v:
            out.append(dict(id=f"pixabay:{h['id']}", title=h["tags"], seconds=h["duration"], author=h["user"], url=h["pageURL"],
                            license="Pixabay Content License", file=v["url"], size=f"{v['width']}x{v['height']}"))
    return out


def ytdlp(*args):
    r = subprocess.run([sys.executable, "-m", "yt_dlp", "--no-warnings", "--ignore-config", *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.stdout, r.stderr


def yt_info(vid):
    out, err = ytdlp("-J", "--no-playlist", f"https://www.youtube.com/watch?v={vid}")
    if not out.strip():
        return None
    i = json.loads(out)
    if not i:                                    # geloescht, gesperrt oder Altersgrenze
        return None
    return dict(id=f"yt:{vid}", title=i["title"], seconds=i.get("duration") or 0, author=i.get("channel") or i.get("uploader") or "?",
                url=f"https://www.youtube.com/watch?v={vid}", license=i.get("license") or "Standard", date=i.get("upload_date") or "", views=i.get("view_count") or 0, size=f"{i.get('width')}x{i.get('height')}")


COMPILATION = re.compile(r"compilation|try not to laugh|best of|funniest|\d+ ?min|part ?\d|#\d+", re.I)


def youtube(query, n, comp=False, cc=False, months=0, views=0):
    """YouTube-Videos suchen. comp=True nimmt auch Sammelvideos, cc=True nur Videos mit CC-BY-Lizenz, months=6 nur Videos aus den letzten 6 Monaten,
    views=100000 nur Videos mit mindestens so vielen Aufrufen. Meistgesehene zuerst."""
    oldest = f"{date.today() - timedelta(days=round(months * 30.5)):%Y%m%d}" if months else ""
    u = "https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": query, "sp": "EgIwAQ==" if cc else "EgQIBRAB" if 0 < months <= 12 else "EgIQAQ=="})
    out, err = ytdlp("--flat-playlist", "-j", "--playlist-end", str(n * 3), u)
    c = [json.loads(x) for x in out.splitlines() if x.startswith("{")]
    c = [x for x in c if x.get("id") and 0 < (x.get("duration") or 0) <= (900 if comp else 180)
         and (comp or not COMPILATION.search(x.get("title") or ""))]
    with ThreadPoolExecutor(4) as ex:
        hits = [i for i in ex.map(yt_info, [x["id"] for x in c[:n]]) if i and (not cc or i["license"] == CC) and i["date"] >= oldest and i["views"] >= views]
    return sorted(hits, key=lambda i: -i["views"])


def cmd_clip_search(a):
    q = " ".join(a.query)
    hits = pixabay(q, a.n) if a.source == "pixabay" else youtube(q, a.n, a.compilations, a.cc, a.months, a.min_views)
    for h in hits:
        print(f"{h['id']:22} {h['seconds']:4.0f} s {h['size']:>10}  {h.get('date', ''):8}  {h.get('views', 0):>9} Aufrufe  {'CC-BY' if h['license'] == CC else h['license'][:8]:8}  {h['title'][:60]}  | {h['author']} | {h['url']}")
    print(f"{len(hits)} Clips. Vor dem Laden ansehen, dann: python cats.py clip-get ID --theme \"Orange Cats\"")


def load_clip(x, d):
    kind, _, vid = x.partition(":")
    if kind == "yt" and re.fullmatch(r"[\w-]{11}", vid):
        h = yt_info(vid)
        if not h:
            return x, None, "Video nicht gefunden oder nicht abrufbar"
        name = f"yt_{vid}.mp4"
        out, err = ytdlp("-f", "bv*[height<=1920][ext=mp4]+ba[ext=m4a]/b[ext=mp4]", "--merge-output-format", "mp4", "--no-playlist",
                         "-o", str(d / name), h["url"])
        return (name, h, None) if (d / name).exists() else (x, None, "Download fehlgeschlagen: " + err[-400:])
    if kind == "pixabay" and vid.isdigit():
        j = json.loads(fetch(f"{PIXABAY}?" + urllib.parse.urlencode({"key": pixabay_key(), "id": vid})))["hits"]
        if not j:
            return x, None, "nicht gefunden"
        v = j[0]["videos"].get("medium") or j[0]["videos"]["small"]
        name = f"pixabay_{vid}.mp4"
        (d / name).write_bytes(fetch(v["url"], 200_000_000))
        return name, dict(title=j[0]["tags"], author=j[0]["user"], url=j[0]["pageURL"], license="Pixabay Content License"), None
    return x, None, "unbekannte ID (erwartet yt:... oder pixabay:...)"


def cmd_clip_get(a):
    d, bad = theme_dir(a.theme), 0
    with ThreadPoolExecutor(4) as ex:
        for name, h, err in ex.map(lambda x: load_clip(x, d), a.ids):
            if err:
                bad += 1
                print(f"{name}: {err}")
                continue
            credit(d, name, title=h["title"], author=h["author"], url=h["url"], license=h["license"])
            print(f"Geladen: {d / name}")
    if bad:
        sys.exit(1)


def cmd_clip_scenes(a):
    """Compilation in Szenen zerlegen: eine Zeile pro Szene mit Nummer, Start und Ende."""
    import cv2
    import numpy as np
    for f in map(Path, a.files):
        cap = cv2.VideoCapture(str(f))
        fps = cap.get(cv2.CAP_PROP_FPS) or 30
        w, h = cap.get(cv2.CAP_PROP_FRAME_WIDTH), cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
        cap.release()
        w, h = 160, max(2, round(160 * h / w / 2) * 2)
        p = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", str(f), "-an", "-vf", f"fps={fps},scale={w}:{h}:flags=area", "-f", "rawvideo",
                              "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE, stdin=subprocess.DEVNULL)
        step, n, prev, last, cuts, th = max(1, round(fps / 5)), 0, None, [], [0], []
        while len(b := p.stdout.read(w * h * 3)) == w * h * 3:
            im = np.frombuffer(b, np.uint8).reshape(h, w, 3)
            if prev is not None:
                v = float(cv2.absdiff(im, prev).mean())
                if v > 24 and v > 3 * (np.median(last[-12:]) + 1) and n - cuts[-1] > 0.4 * fps:
                    cuts.append(n)
                last.append(v)
            if n % step == 0:
                th.append(cv2.imencode(".jpg", im)[1])
            prev, n = im, n + 1
        p.wait()
        cuts.append(n)
        sc = [(x / fps, y / fps) for x, y in zip(cuts, cuts[1:]) if y - x >= a.min * fps]
        rows = []
        for i, (x, y) in enumerate(sc):
            r = []
            for t in np.linspace(x + 0.1, y - 0.15, 11):
                im = cv2.imdecode(th[min(len(th) - 1, round(t * fps / step))], 1)
                cv2.putText(im, f"{t:.1f}", (3, h - 5), 0, 0.45, (0, 0, 0), 3)
                cv2.putText(im, f"{t:.1f}", (3, h - 5), 0, 0.45, (0, 255, 255), 1)
                r.append(im)
            cv2.putText(r[0], f"#{i + 1}", (3, 18), 0, 0.6, (0, 0, 0), 4)
            cv2.putText(r[0], f"#{i + 1}", (3, 18), 0, 0.6, (80, 255, 80), 2)
            rows.append(np.hstack(r))
        out = ROOT / "output" / "sheets"
        out.mkdir(parents=True, exist_ok=True)
        k = max(1, 1500 // h)
        for i in range(0, len(rows), k):
            o = out / f"{f.stem}_szenen_{i // k + 1:02d}.jpg"
            cv2.imencode(".jpg", np.vstack(rows[i:i + k]))[1].tofile(str(o))
            print(o)
        write(out / f"{f.stem}_szenen.json", [dict(nr=i + 1, start=round(x, 2), end=round(y, 2)) for i, (x, y) in enumerate(sc)])
        print(f"{f.name}: {len(sc)} Szenen")


def cmd_clip_add(a):
    d, p = theme_dir(a.theme), Path(a.file)
    if (d / p.name).exists():
        sys.exit(f"{d / p.name} gibt es schon")
    shutil.copy2(p, d / p.name)
    credit(d, p.name, title=a.title or p.stem, author=a.author, url=a.url, license=a.permission)
    print(f"Uebernommen: {d / p.name}")


def credits_text(plan, base):
    """Quellenangaben fuer die Videobeschreibung und Liste der Clips ohne geklaerte Quelle."""
    lines, missing = [], []
    for src in dict.fromkeys(c["src"] for c in plan["clips"]):
        f = (base / src).resolve()
        c = read(f.parent / "credits.json", {}).get(f.name)
        if not c:
            missing.append(src)
        elif c["license"] == CC:
            lines.append(f"\"{c['title']}\" by {c['author']}, {c['url']}, CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/), edited")
        elif c["url"].startswith("https://www.youtube.com/"):
            lines.append(f"\"{c['title']}\" by {c['author']}, {c['url']}")
        elif c["author"]:
            lines.append(f"{c['author']} {c['url']}".strip())
    return "Clips:\n" + "\n".join(dict.fromkeys(lines)) + "\n" if lines else "", missing


def check_post(plan):
    """Fehler in Titel, Begleittext und Tags. Leere Liste = in Ordnung."""
    p, err = plan.get("post") or {}, []
    title, text, tags = str(p.get("title", "")).strip(), str(p.get("text", "")).strip(), p.get("tags") or []
    if not title or len(title) > 100:
        err.append("post.title fehlt oder ist laenger als 100 Zeichen")
    if not text:
        err.append("post.text (Begleittext) fehlt")
    if not isinstance(tags, list) or not 1 <= len(tags) <= MAX_TAGS:
        err.append(f"post.tags braucht 1 bis {MAX_TAGS} Tags")
    else:
        bad = [t for t in tags if not isinstance(t, str) or not re.fullmatch(r"\w+", t)]
        if bad:
            err.append(f"Tags ohne #, Leer- und Sonderzeichen schreiben: {bad}")
        elif len({t.lower() for t in tags}) < len(tags):
            err.append("Tags sind doppelt")
    if "<" in title + text or ">" in title + text:
        err.append("YouTube erlaubt die Zeichen < und > nicht")
    return err


def post_desc(plan, base):
    """Beschreibung fuer YouTube: Begleittext, Quellen, Tags."""
    credit_lines, missing = credits_text(plan, base)
    p = plan["post"]
    return "\n\n".join(x for x in (p["text"].strip(), credit_lines.strip(), " ".join("#" + t for t in p["tags"])) if x), missing


def write_post(plan, base, name):
    """Titel und Beschreibung (Begleittext, Quellen, Tags) nach posts/ und neben das Video schreiben."""
    p, (desc, missing) = plan["post"], post_desc(plan, base)
    files = [ROOT / "posts" / f"{name}.txt", ROOT / "output" / f"{name}_beschreibung.txt"]
    for f in files:
        f.parent.mkdir(exist_ok=True)
        f.write_text(f"Titel:\n{p['title'].strip()}\n\nBeschreibung:\n{desc}\n", encoding="utf-8")
    return files[0], missing


def cmd_text(a):
    bad = 0
    for f in (Path(x).resolve() for x in a.plans):
        plan = json.loads(f.read_text(encoding="utf-8"))
        err = check_post(plan)
        if err:
            bad += 1
            print(f"{f.name}:", *err, sep="\n  - ")
            continue
        o, missing = write_post(plan, f.parent, f.stem)
        print(f"Text: {o}", *(f"  Keine Quelle hinterlegt fuer {m}" for m in missing), sep="\n")
    if bad:
        sys.exit(1)


def register(sub):
    p = sub.add_parser("text", help="Titel, Begleittext und Tags ohne neues Rendern schreiben"); p.add_argument("plans", nargs="+")
    p.set_defaults(f=cmd_text)
    p = sub.add_parser("sound-search", help="neue Meme-Sounds suchen"); p.add_argument("query", nargs="+"); p.add_argument("-n", type=int, default=15)
    p.set_defaults(f=cmd_sound_search)
    p = sub.add_parser("sound-get", help="gefundenen Sound laden"); p.add_argument("file"); p.add_argument("--name"); p.add_argument("--use", required=True)
    p.set_defaults(f=cmd_sound_get)
    p = sub.add_parser("sound-add", help="eigene Sounddatei aufnehmen"); p.add_argument("file"); p.add_argument("--name"); p.add_argument("--use", required=True)
    p.add_argument("--source", default="eigene Datei"); p.set_defaults(f=cmd_sound_add)
    p = sub.add_parser("sound-list", help="Sounds und Sperren anzeigen"); p.set_defaults(f=cmd_sound_list)
    p = sub.add_parser("clip-search", help="Clips suchen"); p.add_argument("query", nargs="+")
    p.add_argument("--source", choices=["youtube", "pixabay"], default="youtube"); p.add_argument("-n", type=int, default=12)
    p.add_argument("--compilations", action="store_true", help="auch Sammelvideos bis 15 Minuten")
    p.add_argument("--cc", action="store_true", help="nur Videos mit Creative-Commons-Lizenz")
    p.add_argument("--months", type=float, default=0, help="nur Videos, die hoechstens so viele Monate alt sind")
    p.add_argument("--min-views", type=int, default=0, help="nur Videos mit mindestens so vielen Aufrufen")
    p.set_defaults(f=cmd_clip_search)
    p = sub.add_parser("clip-get", help="gefundene Clips laden"); p.add_argument("ids", nargs="+"); p.add_argument("--theme", required=True)
    p.set_defaults(f=cmd_clip_get)
    p = sub.add_parser("clip-scenes", help="Compilation in Szenen zerlegen"); p.add_argument("files", nargs="+")
    p.add_argument("--min", type=float, default=2.0, help="kuerzere Szenen weglassen (s)"); p.set_defaults(f=cmd_clip_scenes)
    p = sub.add_parser("clip-add", help="eigenen oder freigegebenen Clip aufnehmen"); p.add_argument("file"); p.add_argument("--theme", required=True)
    p.add_argument("--author", default=""); p.add_argument("--url", default=""); p.add_argument("--title")
    p.add_argument("--permission", required=True, help="z. B. 'eigene Aufnahme' oder 'Erlaubnis per DM vom 02.01.2027'")
    p.set_defaults(f=cmd_clip_add)
