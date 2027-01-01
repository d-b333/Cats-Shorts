"""Zwischenbilder fuer Zeitlupe mit RIFE v4.6 (MIT, laeuft auch ohne Grafikkarte).
Programm von https://github.com/nihui/rife-ncnn-vulkan/releases nach tools/rife entpacken oder RIFE setzen.
Aufruf: python zeitlupe.py <bilderordner> <zielordner> [faktor=4] [--cpu]
"""
import glob, os, shutil, subprocess, sys
import cv2

arg = [a for a in sys.argv[1:] if not a.startswith("--")]
if len(arg) < 2:
    sys.exit(__doc__)
src, dst, k = arg[0], os.path.abspath(arg[1]), int(arg[2]) if len(arg) > 2 else 4
R = os.path.abspath(os.environ.get("RIFE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools", "rife")))
exe = next((p for p in (os.path.join(R, "rife-ncnn-vulkan" + e) for e in (".exe", "")) if os.path.exists(p)), None)
if not exe:
    sys.exit(f"RIFE nicht gefunden in {R}")
if os.path.exists(dst) and os.listdir(dst):
    sys.exit(f"{dst} ist nicht leer")
tmp = dst + "_ein"
os.makedirs(tmp)                                 # bricht ab, wenn es den Ordner schon gibt
os.makedirs(dst, exist_ok=True)
files = sorted(f for e in ("jpg", "png") for f in glob.glob(f"{src}/*.{e}"))
for n, f in enumerate(files):
    im = cv2.imread(f)
    h, w = im.shape[:2]                          # Vielfache von 32, sonst zerstoert RIFE auf dem Prozessor das Bild
    cv2.imwrite(f"{tmp}/{n:04d}.png", cv2.copyMakeBorder(im, 0, -h % 32, 0, -w % 32, cv2.BORDER_REPLICATE))
r = subprocess.run([exe, "-i", tmp, "-o", dst, "-m", os.path.join(R, "rife-v4.6"), "-n", str(len(files) * k), "-j", "1:4:1",
                    *(["-g", "-1"] if "--cpu" in sys.argv else [])], capture_output=True, text=True)
shutil.rmtree(tmp)
out = glob.glob(dst + "/*.png")
if len(out) != len(files) * k:
    sys.exit(r.stderr[-800:])
for f in out:
    cv2.imwrite(f, cv2.imread(f)[:h, :w])
print(len(out), "Bilder in", dst)
