"""Nachschub fuer cats.py: Sound-Abwechslung, neue Sounds, Clips mit geklaerter Lizenz und Quellenangaben."""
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
from pathlib import Path

ROOT = Path(__file__).resolve().parent
UA = {"User-Agent": "Mozilla/5.0 (cats-shorts)"}
MYINSTANTS = "https://www.myinstants.com"
PIXABAY = "https://pixabay.com/api/videos/"
CC = "Creative Commons Attribution license (reuse allowed)"
PAUSE = 2          # so viele Reels lang ist ein benutzter Sound gesperrt
NEW_MIN = 3        # so viele noch nie benutzte Sounds braucht jedes Reel
CORE = {"buzzer": 99, "vine-boom": 3}      # Markenzeichen: immer erlaubt, hoechstens so oft pro Reel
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
    return dict(id=f"yt:{vid}", title=i["title"], seconds=i.get("duration") or 0, author=i.get("channel") or i.get("uploader") or "?",
                url=f"https://www.youtube.com/watch?v={vid}", license=i.get("license") or "Standard", size=f"{i.get('width')}x{i.get('height')}")


COMPILATION = re.compile(r"compilation|try not to laugh|best of|funniest|\d+ ?min|part ?\d|#\d+", re.I)


def youtube_cc(query, n):
    """YouTube-Videos mit CC-BY-Lizenz. Sammelvideos fallen raus: deren Ersteller besitzen die Clips meist nicht."""
    u = "https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": query, "sp": "EgIwAQ=="})
    out, err = ytdlp("--flat-playlist", "-j", "--playlist-end", str(n * 3), u)
    c = [json.loads(x) for x in out.splitlines() if x.startswith("{")]
    c = [x for x in c if x.get("id") and 0 < (x.get("duration") or 0) <= 180 and not COMPILATION.search(x.get("title") or "")]
    with ThreadPoolExecutor(4) as ex:
        return [i for i in ex.map(yt_info, [x["id"] for x in c[:n]]) if i and i["license"] == CC]


def cmd_clip_search(a):
    q = " ".join(a.query)
    hits = pixabay(q, a.n) if a.source == "pixabay" else youtube_cc(q, a.n)
    for h in hits:
        print(f"{h['id']:22} {h['seconds']:4.0f} s {h['size']:>10}  {h['title'][:60]}  | {h['author']} | {h['url']}")
    print(f"{len(hits)} Clips. Vor dem Laden ansehen, dann: python cats.py clip-get ID --theme \"Orange Cats\"")


def cmd_clip_get(a):
    d = theme_dir(a.theme)
    for x in a.ids:
        kind, _, vid = x.partition(":")
        if kind == "yt" and re.fullmatch(r"[\w-]{11}", vid):
            h = yt_info(vid)
            if not h or h["license"] != CC:
                sys.exit(f"{x}: keine Creative-Commons-Lizenz, wird nicht geladen. Mit Erlaubnis des Urhebers: Datei schicken lassen, dann clip-add")
            name = f"yt_{vid}.mp4"
            out, err = ytdlp("-f", "bv*[height<=1920][ext=mp4]+ba[ext=m4a]/b[ext=mp4]", "--merge-output-format", "mp4", "--no-playlist",
                             "-o", str(d / name), h["url"])
            if not (d / name).exists():
                sys.exit(f"{x}: Download fehlgeschlagen\n{err[-400:]}")
        elif kind == "pixabay" and vid.isdigit():
            q = urllib.parse.urlencode({"key": pixabay_key(), "id": vid})
            j = json.loads(fetch(f"{PIXABAY}?{q}"))["hits"]
            if not j:
                sys.exit(f"{x}: nicht gefunden")
            v = j[0]["videos"].get("medium") or j[0]["videos"]["small"]
            h = dict(title=j[0]["tags"], author=j[0]["user"], url=j[0]["pageURL"], license="Pixabay Content License")
            name = f"pixabay_{vid}.mp4"
            (d / name).write_bytes(fetch(v["url"], 200_000_000))
        else:
            sys.exit(f"Unbekannte ID: {x} (erwartet yt:... oder pixabay:...)")
        credit(d, name, title=h["title"], author=h["author"], url=h["url"], license=h["license"])
        print(f"Geladen: {d / name}")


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
        elif c["author"]:
            lines.append(f"{c['author']} {c['url']}".strip())
    return "Clips:\n" + "\n".join(lines) + "\n" if lines else "", missing


def register(sub):
    p = sub.add_parser("sound-search", help="neue Meme-Sounds suchen"); p.add_argument("query", nargs="+"); p.add_argument("-n", type=int, default=15)
    p.set_defaults(f=cmd_sound_search)
    p = sub.add_parser("sound-get", help="gefundenen Sound laden"); p.add_argument("file"); p.add_argument("--name"); p.add_argument("--use", required=True)
    p.set_defaults(f=cmd_sound_get)
    p = sub.add_parser("sound-add", help="eigene Sounddatei aufnehmen"); p.add_argument("file"); p.add_argument("--name"); p.add_argument("--use", required=True)
    p.add_argument("--source", default="eigene Datei"); p.set_defaults(f=cmd_sound_add)
    p = sub.add_parser("sound-list", help="Sounds und Sperren anzeigen"); p.set_defaults(f=cmd_sound_list)
    p = sub.add_parser("clip-search", help="frei nutzbare Clips suchen"); p.add_argument("query", nargs="+")
    p.add_argument("--source", choices=["youtube", "pixabay"], default="youtube"); p.add_argument("-n", type=int, default=12)
    p.set_defaults(f=cmd_clip_search)
    p = sub.add_parser("clip-get", help="gefundene Clips laden"); p.add_argument("ids", nargs="+"); p.add_argument("--theme", required=True)
    p.set_defaults(f=cmd_clip_get)
    p = sub.add_parser("clip-add", help="eigenen oder freigegebenen Clip aufnehmen"); p.add_argument("file"); p.add_argument("--theme", required=True)
    p.add_argument("--author", default=""); p.add_argument("--url", default=""); p.add_argument("--title")
    p.add_argument("--permission", required=True, help="z. B. 'eigene Aufnahme' oder 'Erlaubnis per DM vom 02.01.2027'")
    p.set_defaults(f=cmd_clip_add)
