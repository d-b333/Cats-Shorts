# Cats-Shorts

Baut Katzen-Shorts (1080x1920, 30 fps) im Format:

1. Katzen-Clip mit Überschrift
2. Buzzer-Karte, z. B. „Greedy Cats“, „Orange Cats“, „Black Cats“
3. nächster Katzen-Clip, und so weiter

Dazu kommen Meme-Sounds an passenden Stellen, Standbilder mit Zoom, Wackeln und Musik. Clips werden auf gleiche Lautstärke gebracht und unter Soundeffekten leiser.

**Videos und Sounds gehören nicht ins Repo** (Urheberrecht). Die `.gitignore` lässt nur Skript, Pläne und Anleitung zu.

## Einrichtung

Benötigt Python 3.12 und ffmpeg im `PATH`, dazu die Schrift Rubik Bold (sonst Poppins oder Arial) und unter Windows „Segoe UI Emoji“.

```
pip install -r requirements.txt
python cats.py sounds "ORDNER_MIT_SOUNDS"
```

Der zweite Befehl kopiert alle in `sounds.json` genannten Dateien nach `sounds/` und meldet fehlende. Neue Sounds dort eintragen: `file`, optional `start` und `dur` (Ausschnitt in Sekunden) sowie `gain` (dB).

## Benutzung

1. Clips in einen Ordner pro Thema legen, z. B. `clips/Orange Cats/`.
2. Bildbögen mit Zeitangaben erzeugen und die lustigen Momente suchen:
   ```
   python cats.py sheet "clips/Orange Cats"
   ```
3. Plan in `plans/` schreiben (siehe unten) und rendern:
   ```
   python cats.py render plans/test_orange_cats.json
   ```

Das Video landet in `output/`, daneben eine `.log.json` mit allen Sound-Zeitpunkten.

## Begleittext und Tags

Jeder Plan braucht das Feld `post` mit Titel (höchstens 100 Zeichen), Begleittext und 1 bis 10 Tags ohne `#`. Fehlt etwas, bricht `render` ab. Daraus entsteht `posts/<Plan>.txt` mit Titel und fertiger Beschreibung: Begleittext, Quellenangaben, Tags. Eine Kopie liegt als `output/<Plan>_beschreibung.txt` neben dem Video. Nach einer Textänderung reicht:

```
python cats.py text plans/criminal_cats_01.json
```

## Thumbnail

`render` baut zu jedem Reel auch `output/<Plan>_thumbnail.jpg` (1080x1920). Ohne Angaben nimmt es das erste Standbild und den Kartentext. Besser ist ein eigenes Feld `thumb` im Plan:

```json
"thumb": {"clip": 5, "t": 279.6, "view": [1088, 420, 820], "text": "WANTED|OVER A 🥒", "pos": "bottom"}
```

| Feld | Bedeutung |
|---|---|
| `clip`, `t` | Nummer des Clips im Plan (ab 1) und Sekunde im Quellvideo |
| `view` | Ausschnitt `[Mitte x, Mitte y, Höhe]` in Pixeln des Quellvideos, immer 9:16 |
| `text` | Schlagzeile, 2 bis 4 Wörter, neue Zeile mit <code>&#124;</code> |
| `pos`, `color` | `top` (Standard) oder `bottom`, Textfarbe (Standard: Gelb) |
| `bright` | Bild aufhellen, wie beim Clip |
| `arrow`, `circle` | roter Pfeil `[x0, y0, x1, y1]` (Spitze zuletzt) und Kreis `[x, y, Radius]`, Anteile 0 bis 1 |

Nur das Thumbnail neu bauen: `python cats.py thumb plans/criminal_cats_01.json`

Hochladen am PC: YouTube Studio, Inhalte, Shorts, Short öffnen, unter „Thumbnail“ die Datei hochladen. Das Konto muss dafür bestätigt sein. Die Bilder bleiben lokal, weil sie Szenen aus fremden Videos zeigen.

Mit `thumb.src` kommt das Bild aus einer anderen Datei als der Clip, z. B. ohne eingeblendete Anzeige. `view` ist Bildmitte x, Bildmitte y und Höhe des Ausschnitts.

## Gesprochene Frage statt Buzzer

Ein Clip mit dem Feld `ask` bekommt danach statt der Buzzer-Karte eine gesprochene Frage an die Zuschauer:

```json
"ask": {"text": "Would you|live with him?", "cta": "Write it in|the comments 👇", "clip": 1, "t": 318.95, "view": [985, 540, 1080]}
```

`text` steht oben, `cta` erscheint unten, sobald der zweite Satz gesprochen wird. `clip`, `t` und `view` wählen das Hintergrundbild wie beim Thumbnail, ohne Angabe ist es das Ende des Clips davor. Gesprochen wird mit der lokalen Erzählstimme (siehe Abschnitt Erzähler). Optional: `say` (Liste, falls anders gesprochen als geschrieben), `rate` (Tempo, je Stufe 5 %), `gain` (dB), `dim` (Helligkeit des Hintergrunds, 0 bis 1) `panels` (alle Kandidaten nebeneinander mit ihrer Nummer statt eines Hintergrundbilds, für Fragen wie „Who wins?“: Liste aus `{"clip": 1, "t": 349.9, "view": [1115, 540, 1080], "w": 440}`, `w` ist der Breitenanteil) und `file` (eigene Aufnahme, Pfad relativ zum Plan).

## Erzähler

Das Feld `say` lässt eine Figur sprechen, zum Beispiel die Gedanken der Katze. Der Text erscheint dazu in kurzen Stücken im Bild:

```json
"say": [{"t": 347.25, "text": "You are in my parking spot.", "rate": 0}]
```

`t` ist die Zeit im Quellvideo. Gesprochen wird mit der Erzählstimme oder mit einer eigenen Aufnahme (`"file": "../sounds/meine_aufnahme.wav"`, `text` bleibt als Einblendung). `rate` ändert das Tempo in Schritten von 5 %, `pitch` über 1 macht die Stimme höher und schneller. Clipton und Effekte werden währenddessen leiser. Optional: `show` (anderer Text im Bild), `gain` (dB), `dt` (Versatz in Sekunden).

Besser als über laufendem Bild wirkt der Erzähler in einem Highlight-Standbild:

```json
"freeze": [{"t": 349.2, "zoom": 1.35, "focus": [0.38, 0.72], "spot": [0.38, 0.74, 0.27],
            "say": {"text": "Kevin does not share his driveway.", "y": 760}}]
```

Das Bild friert ein, `spot` (Mitte x, Mitte y, Radius als Anteil der Breite) lässt nur die Katze hell, der Satz wird gesprochen, dann läuft der Clip weiter. Die Länge ergibt sich aus dem Satz. `y` ist die Höhe des Textes im Bild (Standard 1340), damit er die Katze nicht verdeckt. Der Vine Boom entfällt hier, eigene Sounds gehen über `sfx`.

### Erzählstimme einrichten

Die Stimme kommt von [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS) (Apache-2.0) und läuft komplett lokal. Sie braucht eine eigene Python-Umgebung:

```
uv venv ../.venv-tts --python 3.12
uv pip install --python ../.venv-tts torch torchaudio --index-url https://download.pytorch.org/whl/cu126
uv pip install --python ../.venv-tts qwen-tts
huggingface-cli download Qwen/Qwen3-TTS-12Hz-0.6B-Base --local-dir ../.modelle/Qwen3-TTS-0.6B-Base
```

Dazu gehören zwei Dateien in `sounds/`: eine kurze Sprachprobe `erzaehler.wav` und `erzaehler.json` mit `ref`, `ref_text` (was in der Probe gesagt wird), `model` und `python` (Pfade relativ zu `sounds/`). Die verwendete Probe wurde mit dem VoiceDesign-Modell aus einer Beschreibung entworfen und ahmt keine echte Person nach. Nur Stimmen verwenden, die man verwenden darf.

Die Grafikkarte wird nur benutzt, wenn sie frei ist. Sonst rechnet der Prozessor mit niedrigster Priorität. Erzwingen mit der Umgebungsvariable `CATS_TTS=cuda` oder `cpu`. Fertige Sätze werden in `sounds/` gemerkt.

## Kontrolle und Probeläufe

```
python cats.py render PLAN.json --probe     nur ausprobieren: sperrt keine Sounds, schreibt keine Texte
python cats.py check PLAN.json              fertiges Video messen
```

`check` meldet Übergangseffekte der Quelle am Clipende, zu lange Clips und Standbilder, zu viel Erzähler, zu viele Effekte, einen ruhigen Anfang, stille Stellen, verdeckte Sounds, abgeschnittene Sprüche (Sounds mit `"speech": true` in `sounds.json`) und Ausschnitte, die in den unscharfen Seitenbalken der Quelle ragen. Dazu entsteht `output/<Plan>_kontrolle.jpg` mit den wichtigen Bildern. Die Zielwerte und ihre Herkunft stehen in [STRATEGIE.md](STRATEGIE.md).

`Vergroesserung` zeigt pro Clip, wie stark die Quelle hochskaliert wird. 1,0 wäre echtes 1080p. Ein Hochkant-Ausschnitt aus einem Querformat-Video mit 1080p liegt schon bei 1,54, jeder Zoom kommt dazu. Ab 2,0 warnt `check`. Nachschärfen lässt sich mit `SHARP` oben in `cats.py` einstellen.

Mit `"buzz": 4` im Plan wird der Buzzer um 4 dB lauter.

## Hochladen auf YouTube

Läuft über die YouTube Data API von Google, ohne Zusatzpakete. Standardkontingent: 100 Uploads pro Tag.

Einmalig einrichten:

1. In der [Google Cloud Console](https://console.cloud.google.com/) ein Projekt anlegen und dort die „YouTube Data API v3“ aktivieren.
2. Den OAuth-Zustimmungsbildschirm einrichten, Zielgruppe „Extern“. Danach den Status auf „In Produktion“ stellen: Im Status „Test“ läuft die Anmeldung nach 7 Tagen ab.
3. Einen OAuth-Client vom Typ „Desktop-App“ anlegen, die JSON-Datei herunterladen und als `client_secret.json` in diesen Ordner legen.
4. `python cats.py upload-login` starten und im Browser den Kanal auswählen. Google warnt dabei eventuell vor einer nicht überprüften App, das ist die eigene.

Danach pro Reel:

```
python cats.py upload plans/criminal_cats_01.json                            privat hochladen
python cats.py upload plans/criminal_cats_01.json --at "2027-01-02 18:00"    zum Termin veröffentlichen (Ortszeit)
python cats.py upload plans/criminal_cats_01.json --public                   sofort veröffentlichen
python cats.py upload plans/criminal_cats_01.json --thumb-only               nur das Thumbnail neu setzen
```

Titel, Beschreibung, Quellen und Tags kommen aus dem Plan, das Thumbnail aus `output/`. Vor dem Hochladen zeigt der Befehl alles an und fragt nach (`--yes` überspringt das). Ein Reel wird nur mit `--again` ein zweites Mal hochgeladen. Als „speziell für Kinder“ gilt ein Reel nur mit `"kids": true` in `post`.

`client_secret.json`, `youtube_token.json` und `upload_history.json` bleiben lokal und gehören nie ins Repo.

## Abwechslung bei den Sounds

`render` bricht ab, wenn ein Reel zu ähnlich klingt. Regeln (oben in `sources.py` änderbar):

- Ein Sound ist nach der Benutzung für die nächsten 2 Reels gesperrt. Ausnahmen: Buzzer und Vine Boom.
- Jedes Reel braucht mindestens 3 noch nie benutzte Sounds.
- Kein Sound öfter als 4-mal pro Reel, Vine Boom höchstens 3-mal.

Die beiden `test_`-Pläne sind älter als diese Regeln oder haben keinen Begleittext und brauchen `--force`. Der Verlauf steht lokal in `sound_history.json`.

```
python cats.py sound-list                                   # frei, gesperrt oder neu
python cats.py sound-search huh cat                         # auf myinstants.com suchen
python cats.py sound-get huh-cat-meme.mp3 --use "verwirrt"  # laden und eintragen
python cats.py sound-add "C:/Sounds/boing.wav" --name boing --use "Hüpfen"
```

Meme-Sounds haben meist keine geklärte Lizenz. Neue Sounds vor dem Einsatz anhören.

## Clips beschaffen

```
python cats.py clip-search orange cat                       # YouTube, ohne Compilations (mit --cc nur Creative Commons)
python cats.py clip-search funny cats --compilations          # auch Compilations, bis 15 Minuten
python cats.py clip-search funny cats --compilations --months 6   # nur aus den letzten 6 Monaten
python cats.py clip-search funny cats --compilations --months 6 --min-views 500000   # dazu mit vielen Aufrufen, meistgesehene zuerst
python cats.py clip-search cat --source pixabay             # braucht PIXABAY_API_KEY in .env
python cats.py clip-get yt:VIDEO_ID --theme "Orange Cats"
python cats.py clip-scenes clips/Compilations/yt_VIDEO_ID.mp4  # Compilation in Szenen zerlegen
python cats.py clip-add clip.mp4 --theme "Orange Cats" --author "@name" --url "https://…" --permission "Erlaubnis per DM vom 02.01.2027"
```

`clip-scenes` legt pro Video Übersichtsbilder mit Szenennummern und Zeiten in `output/sheets/` ab. Daraus die Szenen aussuchen und Start und Ende in den Plan übernehmen.

`clip-search` zeigt die Lizenz an: `CC-BY` oder `Standard`. Bei `Standard` gibt es keine Nutzungserlaubnis, der Rechteinhaber kann das Video sperren lassen. Quelle und Lizenz stehen in `clips/<Thema>/credits.json`. Die Quellenangaben kommen automatisch in die Videobeschreibung.

## Spiel-Effekte (vfx.py)

`vfx.py` baut Szenen mit Lebensbalken, Schadenszahlen, Trefferstrahlen, K.o., Kameraruckeln mit Bewegungsunschärfe, Neonschrift hinter der Katze und Zeitlupe. Das Ergebnis ist ein fertiger Clip in 1080x1660, den der Plan wie jeden anderen benutzt. Beispiel: `szenen/boss_cats_01.py`.

1. Szene zuschneiden und als Einzelbilder speichern: `ffmpeg -ss 127.2 -t 2.6 -i quelle.mp4 -vf "crop=640:880:560:200" -q:v 1 vfx_src/roh/%04d.jpg`
2. Doppelte Bilder suchen. Auf 25 oder 30 Bilder aufgefüllte Quellen ruckeln sonst in der Zeitlupe, dafür gibt es `keep` in `Frames`.
3. `python zeitlupe.py vfx_src/roh vfx_src/r3w 4` rechnet die Zwischenbilder (RIFE, ohne Grafikkarte mit `--cpu`, rund 0,3 bis 1,3 s je Bild).
4. Treffer bildgenau notieren und die Szene in `szenen/<Plan>.py` beschreiben.
5. Kontrollbilder: `python vfx.py szenen/<Plan>.py clips/VFX boss_1 --bild 0.5,1.2`. Fertig rendern: dasselbe ohne `--bild`. `VFX_SRC` zeigt auf den Ordner mit den Zwischenbildern.
6. Die ausgegebenen Zeiten (`h1`, `ko`) als Soundzeiten in den Plan übernehmen und die Quelle in `clips/VFX/credits.json` eintragen.

Schrift hinter der Katze braucht eine Maske, z. B. mit `rembg` und dem Modell `birefnet-general-lite`. Das Standardmodell von rembg ist für gewerbliche Nutzung kostenpflichtig. Schwarze Katzen vor dunklem Grund lassen sich nicht sauber freistellen.

`szenen/heavy_cats_01.py` zeigt die zweite Spielart: Katze freistellen und in andere Räume setzen, mit Leuchtanzeige, Trümmern, Lava und passendem Licht auf dem Fell. Die Hintergründe liegen als `bg/<name>.png` im Ordner aus `VFX_SRC`, sie sind KI-Bilder und nicht im Repo.

`python klang.py` berechnet eigene Geräusche (Aufprall, Krachen, Knarzen, Fahrstuhlmusik, Pieptöne) als `sounds/eigen-*.wav`.

## Aufbau eines Plans

```json
{"card": "Orange Cats",
 "post": {"title": "Orange cats share one braincell 🧠", "text": "Today it was not his turn.", "tags": ["cats", "orangecat", "shorts"]},
 "clips": [
  {"src": "../clips/Orange Cats/kueche.mp4", "title": "Orange cat lost his only braincell 💀",
   "start": 1.0, "end": 8.0,
   "freeze": [{"t": 5.2, "len": 1.0, "zoom": 1.9, "focus": [0.4, 0.4]}],
   "sfx": [{"t": 2.4, "s": "metal-pipe", "len": 0.9}, {"t": 4.9, "s": "jump"}],
   "music": [{"t": 1.0, "s": "dexter", "gain": 3}]}
]}
```

Alle Zeiten `t` sind Sekunden im Quellvideo, `src` ist relativ zur Plandatei.

| Feld | Bedeutung |
|---|---|
| `crop` | Ausschnitt `[x, y, Breite, Höhe]` in Pixeln, z. B. um alte Balken zu entfernen |
| `pan` | Ausschnitt folgt dem Tier: `[[Zeit, x], ...]`, dazwischen gleitend. Braucht `crop` für Breite und Höhe |
| `fit` | `cover` füllt die Fläche, `blur` zeigt das ganze Bild vor unscharfem Hintergrund (Standard: automatisch) |
| `cut` | Stellen, die herausfallen: `[[von, bis]]` |
| `freeze` | Standbild mit Zoom auf `focus` (Anteile 0 bis 1). Ohne `sfx` spielt der Vine Boom. Optional `spot` (Spotlight) und `say` (Erzähler) |
| `bright` | dunkle Clips aufhellen, z. B. `1.5` (Standard: `1`) |
| `shake` | Bild wackelt: `[[von, bis]]` |
| `punch` | kurzer Zoom-Ruck auf einen Treffer: `[{"t": 348.3, "focus": [0.38, 0.6], "zoom": 1.08}]` |
| `sfx` | Soundeffekte, optional `gain` (dB), `len` (Sekunden), `speed` (schneller = höher) und `dt` (Versatz) |
| `music` | wie `sfx`, aber leiser und unter Effekten abgesenkt |
| `card` | `false` lässt die Buzzer-Karte nach diesem Clip weg, z. B. beim letzten |
| `audio` | Clipton in dB lauter oder leiser, `null` schaltet ihn stumm |
