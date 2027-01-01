"""Erzaehlstimme mit Qwen3-TTS, komplett lokal. Laeuft in einer eigenen Python-Umgebung (siehe README) und wird von cats.py gestartet.

  python stimme.py AUFTRAG.json

AUFTRAG.json: {"model": Ordner, "ref": WAV der Erzaehlstimme, "ref_text": was dort gesagt wird, "jobs": [{"text": ..., "out": WAV}, ...]}
"""
import ctypes
import json
import os
import subprocess
import sys

os.environ["HF_HUB_OFFLINE"] = "1"               # nie ins Internet
os.environ["PYTHONUTF8"] = "1"


def device():
    """Grafikkarte nur, wenn sie wirklich frei ist. Sonst Prozessor, damit ein laufendes Spiel nicht ruckelt."""
    want = os.environ.get("CATS_TTS", "auto")
    if want in ("cpu", "cuda"):
        return want
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=memory.free,utilization.gpu", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout
        free, load = map(int, r.splitlines()[0].split(","))
        return "cuda" if free > 5000 and load < 30 else "cpu"
    except (OSError, ValueError, IndexError):
        return "cpu"


def main():
    a = json.loads(open(sys.argv[1], encoding="utf-8").read())
    dev = device()
    if dev == "cpu" and os.name == "nt":         # niedrigste Prioritaet: alles andere geht vor
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetPriorityClass(ctypes.c_void_p(k.GetCurrentProcess()), 0x40)
    import soundfile as sf
    import torch
    from qwen_tts import Qwen3TTSModel
    if dev == "cpu":
        torch.set_num_threads(4)
    m = Qwen3TTSModel.from_pretrained(a["model"], device_map="cuda:0" if dev == "cuda" else "cpu", dtype=torch.bfloat16, attn_implementation="sdpa")
    voice = m.create_voice_clone_prompt(ref_audio=a["ref"], ref_text=a["ref_text"], x_vector_only_mode=False)
    for j in a["jobs"]:
        torch.manual_seed(j.get("seed", 1))
        w, sr = m.generate_voice_clone(text=j["text"], language="English", voice_clone_prompt=voice, max_new_tokens=60 + 12 * len(j["text"].split()) + 40)
        sf.write(j["out"], w[0], sr)
        print(f"Stimme ({dev}): {len(w[0]) / sr:.1f} s", flush=True)


if __name__ == "__main__":
    main()
