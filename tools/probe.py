"""Compile the engine probe once and run its parts side by side:  python tools/probe.py
Every part must pass. The programs' loudness goes to build/levels.txt (tools/bank.py --level)."""
import os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
root = Path(__file__).resolve().parents[1]
sdk = Path(os.environ.get("MPC_SDK", root.parents[1])).resolve()
sys.path.insert(0, str(sdk / "tools"))
from build import find_zig
os.chdir(root)
Path("build").mkdir(parents=True, exist_ok=True)
exe = root / "build" / ("probe" + (".exe" if os.name == "nt" else ""))
subprocess.run(find_zig() + ["c++", "-std=c++17", "-O2", "-I" + str(sdk / "framework"), "-o", str(exe), "tests/probe.cpp"], check=True)
SPLIT = 8
parts = [["clean"], ["ear"], ["ways"], ["hands"], ["knobs"], ["stress"]] + [["programs", str(k), str(SPLIT)] for k in range(SPLIT)]
def run(p):
    r = subprocess.run([str(exe)] + p, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return p, r.returncode, r.stdout.decode(errors="replace")
with ThreadPoolExecutor(max_workers=min(8, max(1, (os.cpu_count() or 4) - 2))) as ex:
    done = list(ex.map(run, parts))
done.append(run(["speed"]))                         # alone, so the figure means something
for p, code, out in done:
    print(out.rstrip())
    if code: print("FAILED part", *p)
Path("build/levels.txt").write_text("".join(Path("build/levels_%d.txt" % k).read_text() for k in range(SPLIT)))
bad = [p for p, code, _ in done if code]
print("probe: all checks passed" if not bad else "probe: %d parts failed" % len(bad))
sys.exit(bool(bad))
