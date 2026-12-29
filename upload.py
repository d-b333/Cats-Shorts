"""Fertige Reels ueber die kostenlose YouTube Data API hochladen: Video, Titel, Beschreibung, Tags, Thumbnail, Termin.

Zugangsdaten liegen nur lokal: client_secret.json (aus der Google Cloud Console) und youtube_token.json (nach upload-login).
"""
import base64
import hashlib
import http.server
import json
import os
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime, timezone
from pathlib import Path

import sources

ROOT = Path(__file__).resolve().parent
API = "https://youtube.googleapis.com"
AUTH, TOKEN = "https://accounts.google.com/o/oauth2/v2/auth", "https://oauth2.googleapis.com/token"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly"]
SECRET, TOKENS, HISTORY = ROOT / "client_secret.json", ROOT / "youtube_token.json", ROOT / "upload_history.json"
CHUNK = 8 * 1024 * 1024        # muss ein Vielfaches von 256 KiB sein
CATEGORY = "15"                # Tiere
WAIT, POLL = 900, 10           # so lange auf die Verarbeitung warten, so oft nachfragen (Sekunden)


class ApiError(Exception):
    def __init__(self, code, text):
        super().__init__(f"HTTP {code}: {text}")
        self.code, self.text = code, text


def http_call(method, url, data=None, headers=None, timeout=120):
    """Liefert (Status, Kopfzeilen, Inhalt). 308 ist beim Hochladen in Teilen kein Fehler."""
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        body = e.read()
        if e.code == 308:
            return 308, e.headers, body
        try:
            j = json.loads(body)
            x = j.get("error")
            text = x.get("message", "") if isinstance(x, dict) else f"{x} {j.get('error_description', '')}"
        except ValueError:
            text = body[:300].decode("utf-8", "replace")
        raise ApiError(e.code, text.strip()) from None


# ---------------------------------------------------------------- Anmeldung

def client():
    if not SECRET.exists():
        sys.exit("client_secret.json fehlt. Einrichtung: README, Abschnitt 'Hochladen auf YouTube'")
    c = json.loads(SECRET.read_text(encoding="utf-8")).get("installed")
    if not c:
        sys.exit("client_secret.json gehoert nicht zu einer 'Desktop-App'. In der Google Cloud Console den Typ 'Desktop-App' waehlen")
    return c


def token_request(**data):
    c = client()
    data.update(client_id=c["client_id"], client_secret=c["client_secret"])
    return json.loads(http_call("POST", TOKEN, urllib.parse.urlencode(data).encode())[2])


def save_token(t, refresh):
    TOKENS.write_text(json.dumps(dict(access=t["access_token"], expires=time.time() + t.get("expires_in", 3600) - 120, refresh=refresh)),
                      encoding="utf-8")
    try:
        os.chmod(TOKENS, 0o600)
    except OSError:
        pass


def cmd_login(a):
    """Anmeldung im Browser. Das Passwort sieht nur Google, hier kommt nur ein Zugriffsschluessel an."""
    c, state, verifier, got = client(), secrets.token_urlsafe(24), secrets.token_urlsafe(64), {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
            ok = secrets.compare_digest(q.get("state", ""), state) and ("code" in q or "error" in q)
            if ok:
                got.update(q)
            self.send_response(200 if ok else 400)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("Fertig, du kannst das Fenster schließen.".encode() if ok else b"Ungueltige Anfrage")

        def log_message(self, *x):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    srv.timeout = 5
    back = f"http://127.0.0.1:{srv.server_port}"
    ch = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    url = AUTH + "?" + urllib.parse.urlencode(dict(client_id=c["client_id"], redirect_uri=back, response_type="code", scope=" ".join(SCOPES),
                                                   state=state, code_challenge=ch, code_challenge_method="S256", access_type="offline", prompt="consent"))
    print("Browser oeffnet sich. Falls nicht, diese Adresse oeffnen:\n" + url, flush=True)
    webbrowser.open(url)
    end = time.time() + 300
    while not got and time.time() < end:
        srv.handle_request()
    srv.server_close()
    if "code" not in got:
        sys.exit("Anmeldung abgebrochen: " + got.get("error", "keine Antwort nach 5 Minuten"))
    t = token_request(grant_type="authorization_code", code=got["code"], code_verifier=verifier, redirect_uri=back)
    if set(SCOPES) - set(t.get("scope", "").split()):
        sys.exit("Es fehlt eine Berechtigung. Bitte upload-login wiederholen und beide Haken setzen")
    if not t.get("refresh_token"):
        sys.exit("Google hat keinen dauerhaften Zugriff erteilt. Bitte upload-login wiederholen")
    save_token(t, t["refresh_token"])
    print("Angemeldet. Kanal:", channel())


def bearer():
    if not TOKENS.exists():
        sys.exit("Noch nicht angemeldet: python cats.py upload-login")
    t = json.loads(TOKENS.read_text(encoding="utf-8"))
    if time.time() > t["expires"]:
        try:
            n = token_request(grant_type="refresh_token", refresh_token=t["refresh"])
        except ApiError as e:
            if "invalid_grant" in e.text:
                sys.exit("Anmeldung abgelaufen: python cats.py upload-login")
            raise
        save_token(n, n.get("refresh_token", t["refresh"]))
        return n["access_token"]
    return t["access"]


def api(method, path, params, data=None, headers=None):
    h = {"Authorization": "Bearer " + bearer(), **(headers or {})}
    return http_call(method, f"{API}{path}?{urllib.parse.urlencode(params)}", data, h)


def channel():
    items = json.loads(api("GET", "/youtube/v3/channels", dict(part="snippet", mine="true"))[2]).get("items")
    if not items:
        sys.exit("Zu diesem Google-Konto gehoert kein YouTube-Kanal")
    return items[0]["snippet"]["title"]


# ---------------------------------------------------------------- Hochladen

def send_video(f, body):
    """In Teilen hochladen. Nach einem Abbruch geht es an der letzten bestaetigten Stelle weiter, nie von vorn."""
    size, meta = f.stat().st_size, json.dumps(body).encode()
    _, h, _ = api("POST", "/upload/youtube/v3/videos", dict(uploadType="resumable", part=",".join(body)), meta,
                  {"Content-Type": "application/json; charset=UTF-8", "X-Upload-Content-Length": str(size), "X-Upload-Content-Type": "video/mp4"})
    url, pos, fails, ask = h["Location"], 0, 0, False
    with open(f, "rb") as s:
        while True:
            head = {"Authorization": "Bearer " + bearer()}
            if ask:                              # nach einem Fehler: Wie viel ist angekommen?
                data, head["Content-Range"] = b"", f"bytes */{size}"
            else:
                s.seek(pos)
                data = s.read(CHUNK)
                head["Content-Range"] = f"bytes {pos}-{pos + len(data) - 1}/{size}"
            try:
                code, h, out = http_call("PUT", url, data, head, 300)
            except (ApiError, OSError) as e:
                if isinstance(e, ApiError) and e.code < 500:
                    raise
                fails += 1
                if fails > 6:
                    sys.exit(f"Upload abgebrochen ({e}). Vor einem neuen Versuch in YouTube Studio nachsehen, ob das Video schon da ist")
                time.sleep(min(30, 2 ** fails))
                ask = True
                continue
            if code != 308:
                return json.loads(out)["id"]
            r = h.get("Range")
            new = int(r.rsplit("-", 1)[1]) + 1 if r else 0
            fails, ask = (0 if new > pos else fails), False
            pos = new
            print(f"  {100 * pos // size} %", flush=True)


def send_thumb(vid, f):
    """Bei Shorts nimmt YouTube das Thumbnail erst an, wenn das Video verarbeitet ist."""
    end = time.time() + WAIT
    while True:
        items = json.loads(api("GET", "/youtube/v3/videos", dict(part="processingDetails", id=vid))[2]).get("items") or [{}]
        st = items[0].get("processingDetails", {}).get("processingStatus")
        if st == "succeeded":
            break
        if st in ("failed", "terminated"):
            return f"YouTube konnte das Video nicht verarbeiten ({st})"
        if time.time() > end:
            return "YouTube verarbeitet das Video noch"
        time.sleep(POLL)
    try:
        api("POST", "/upload/youtube/v3/thumbnails/set", dict(videoId=vid, uploadType="media"), f.read_bytes(), {"Content-Type": "image/jpeg"})
    except ApiError as e:
        return str(e)
    return None


def check_video(f):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration", "-of", "json", str(f)],
                       capture_output=True, text=True, check=True).stdout
    j = json.loads(r)
    w, h, d = j["streams"][0]["width"], j["streams"][0]["height"], float(j["format"]["duration"])
    if w > h or d > 180:
        sys.exit(f"{f.name} ist kein Short (hoechstens 3 Minuten und hochkant): {w}x{h}, {d:.0f} s")


def cmd_upload(a):
    pf = Path(a.plan).resolve()
    plan, name = json.loads(pf.read_text(encoding="utf-8")), pf.stem
    video, thumb = ROOT / "output" / f"{name}.mp4", ROOT / "output" / f"{name}_thumbnail.jpg"
    hist = sources.read(HISTORY, {})
    for f in (video, thumb):
        if not f.exists():
            sys.exit(f"{f} fehlt. Erst rendern: python cats.py render {a.plan}")
    if a.thumb_only:
        if name not in hist:
            sys.exit(f"{name} wurde von hier noch nicht hochgeladen")
        print("Kanal:", channel())
        confirm(a, f"Thumbnail von {hist[name]['url']} ersetzen?")
        err = send_thumb(hist[name]["id"], thumb)
        sys.exit(f"Thumbnail nicht gesetzt: {err}") if err else print("Thumbnail gesetzt")
        return
    if name in hist and not a.again:
        sys.exit(f"{name} ist schon hochgeladen: {hist[name]['url']}. Noch einmal hochladen nur mit --again")
    err = sources.check_post(plan)
    if err:
        sys.exit("Titel, Text oder Tags sind nicht in Ordnung: " + "; ".join(err))
    check_video(video)
    p = plan["post"]
    desc, missing = sources.post_desc(plan, pf.parent)
    if len(desc.encode()) > 5000:
        sys.exit("Die Beschreibung ist laenger als 5000 Bytes")
    status = dict(privacyStatus="public" if a.public else "private", selfDeclaredMadeForKids=bool(p.get("kids", False)))
    when = "sofort OEFFENTLICH" if a.public else "privat (nur du siehst es)"
    if a.at:
        try:
            t = datetime.strptime(a.at, "%Y-%m-%d %H:%M").astimezone()
        except ValueError:
            sys.exit("--at braucht das Format \"2027-01-02 18:00\"")
        if t.timestamp() < time.time() + 900:
            sys.exit("Der Termin muss mindestens 15 Minuten in der Zukunft liegen")
        status["publishAt"] = t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        when = f"geplant, wird OEFFENTLICH am {t:%d.%m.%Y um %H:%M} Uhr"
    body = dict(snippet=dict(title=p["title"].strip(), description=desc, tags=p["tags"], categoryId=CATEGORY, defaultLanguage="en"), status=status)
    print(f"Kanal:        {channel()}\nVideo:        {video}\nThumbnail:    {thumb}\nTitel:        {body['snippet']['title']}\n"
          f"Tags:         {', '.join(p['tags'])}\nFuer Kinder:  {'ja' if status['selfDeclaredMadeForKids'] else 'nein'}\nSichtbarkeit: {when}\n\n{desc}\n")
    for m in missing:
        print("WARNUNG: Keine Quelle hinterlegt fuer", m)
    confirm(a, "So hochladen?")
    vid = send_video(video, body)
    hist[name] = dict(id=vid, url=f"https://www.youtube.com/shorts/{vid}", at=datetime.now().isoformat(timespec="seconds"), status=when)
    sources.write(HISTORY, hist)                 # sofort merken, damit nichts doppelt hochgeladen wird
    print("Hochgeladen:", hist[name]["url"], "\nWarte auf die Verarbeitung fuer das Thumbnail ...", flush=True)
    err = send_thumb(vid, thumb)
    if err:
        sys.exit(f"Das Video ist oben, aber das Thumbnail fehlt: {err}\nSpaeter nachholen: python cats.py upload {a.plan} --thumb-only")
    print("Thumbnail gesetzt. Fertig:", when)


def confirm(a, question):
    if a.yes:
        return
    try:
        ok = input(question + " (ja/nein) ").strip().lower() == "ja"
    except EOFError:
        ok = False
    if not ok:
        sys.exit("Abgebrochen, nichts hochgeladen")


def guarded(f):
    def g(a):
        try:
            f(a)
        except ApiError as e:
            sys.exit(f"YouTube meldet einen Fehler: {e}")
        except urllib.error.URLError as e:
            sys.exit(f"Keine Verbindung: {e.reason}")
    return g


def register(sub):
    p = sub.add_parser("upload-login", help="einmalig mit dem YouTube-Kanal verbinden"); p.set_defaults(f=guarded(cmd_login))
    p = sub.add_parser("upload", help="Reel mit Titel, Beschreibung, Tags und Thumbnail hochladen (Standard: privat)"); p.add_argument("plan")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--public", action="store_true", help="sofort veroeffentlichen")
    g.add_argument("--at", metavar="\"JJJJ-MM-TT HH:MM\"", help="zu diesem Termin veroeffentlichen (Ortszeit)")
    g.add_argument("--thumb-only", action="store_true", help="nur das Thumbnail eines hochgeladenen Reels setzen")
    p.add_argument("--again", action="store_true", help="trotz frueherem Upload noch einmal hochladen")
    p.add_argument("--yes", action="store_true", help="ohne Rueckfrage"); p.set_defaults(f=guarded(cmd_upload))
