"""Paints the print, then runs Blender on tools/render_plates.py, one Blender at a time on this PC (the handbook's stomp3d lock).

    python tools/bake.py [--draft] [PAGE ...] [pointer]
"""
import importlib.util
import os
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image

root = Path(__file__).resolve().parents[1]
hand = Path(os.environ.get("GC_HANDBOOK", root.parent / "GreasyCratez-Handbook"))
sys.path.insert(0, str(hand / "shared/stomp3d"))
sys.path.insert(1, str(hand / "shared"))
spec = importlib.util.spec_from_file_location("stomp3d_bake", hand / "shared/stomp3d/bake.py")
bake = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bake)
subprocess.run([sys.executable, str(root / "tools/panel_paint.py")], check=True)
t = time.time()
bake.lock()
try:
    print("waited %.0f s for the other bakes" % (time.time() - t), flush=True)
    t = time.time()
    r = subprocess.run([bake.BLENDER, "-b", "--factory-startup", "-P", str(root / "tools/render_plates.py"), "--"] + sys.argv[1:], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
finally:
    os.remove(bake.LOCK)                              # ours: lock() made it
text = r.stdout.decode(errors="replace")
print("\n".join(l for l in text.splitlines() if "Error" in l or "Traceback" in l or "line " in l or l.startswith("Rendering")))
print("blender: exit %d after %.0f s" % (r.returncode, time.time() - t))
frames = sorted((root / "build/tmp/pointer").glob("*.png"))
if len(frames) == 61 and "--draft" not in sys.argv and (len(sys.argv) == 1 or "pointer" in sys.argv):
    ims = [Image.open(f).convert("RGBA") for f in frames]
    im = Image.new("RGBA", (ims[0].width, ims[0].height * 61))
    for k, f in enumerate(ims): im.paste(f, (0, k * f.height))
    im.save(root / "tools/chassis/pointer.png", optimize=True)
