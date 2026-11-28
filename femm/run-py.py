#!/usr/bin/env python3
"""Run a pyfemm script on Linux against FEMM 5 (Windows build) under Wine.

Usage: ./run-py.py [-g] [-p PORT] script.py [args...]

pyfemm talks to FEMM over TCP, so the script runs in native Linux Python; only the
FEMM server (femm_headlessw.exe, or femm_gui.exe with -g) runs under Wine.
The script must NOT call femm.openfemm(): this runner starts and connects the session.
"""
import argparse, os, runpy, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "femm5", "bin")
sys.path.insert(0, os.path.join(HERE, "femm5", "pyfemm"))
import femm  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("-g", "--gui", action="store_true")
ap.add_argument("-p", "--port", type=int, default=48015)
ap.add_argument("script"); ap.add_argument("args", nargs=argparse.REMAINDER)
a = ap.parse_args()
env = dict(os.environ, WINEPREFIX=os.path.join(HERE, "wineprefix"))
exe = os.path.join(BIN, "femm_gui.exe" if a.gui else "femm_headlessw.exe")
proc = subprocess.Popen(["wine", exe, "--port", str(a.port)], env=env,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(120):  # wait up to ~60 s for Wine + FEMM to start listening
        try:
            femm._default = femm.FemmSession(port=a.port, launch=False); break
        except Exception:
            time.sleep(0.5)
    else:
        sys.exit("error: FEMM did not start listening on port %d" % a.port)
    sys.argv = [a.script] + a.args
    runpy.run_path(a.script, run_name="__main__")
finally:
    try: femm.closefemm()
    except Exception: pass
    proc.terminate()
