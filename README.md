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

## Aufbau eines Plans

```json
{"card": "Orange Cats", "clips": [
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
| `fit` | `cover` füllt die Fläche, `blur` zeigt das ganze Bild vor unscharfem Hintergrund (Standard: automatisch) |
| `cut` | Stellen, die herausfallen: `[[von, bis]]` |
| `freeze` | Standbild mit Zoom auf `focus` (Anteile 0 bis 1). Ohne `sfx` spielt der Vine Boom |
| `shake` | Bild wackelt: `[[von, bis]]` |
| `sfx` | Soundeffekte, optional `gain` (dB), `len` (Sekunden), `speed` (schneller = höher) und `dt` (Versatz) |
| `music` | wie `sfx`, aber leiser und unter Effekten abgesenkt |
| `audio` | Clipton in dB lauter oder leiser, `null` schaltet ihn stumm |
