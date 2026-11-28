#!/usr/bin/env python3
"""The one and only Python runner for FEMM 5 (Windows build) under Wine.

Usage: ./run-py.py [MODE] [-g] [-i] [-p PORT] script.py [args...]

MODE is auto-detected from the script:
  embedded (default)  FEMM 5's built-in MicroPython. The script is handed to
                      femm_headless/femm_gui with -run; it runs INSIDE FEMM and
                      uses manual Ch.3 commands as globals (no `import femm`).
                      Exit code is FEMM's: 0 ok, 1 script error.
  client (--client)   native Python + pyfemm over TCP. Detected when the script
                      contains `import femm`. Script must NOT call femm.openfemm():
                      the runner starts the server and connects the session.

Options:
  --embedded, --client  force the mode
  -g, --gui             drive femm_gui instead of headless
  -i, --interactive     REPL (embedded: FEMM's own Python REPL; -run is skipped)
  -p, --port N          TCP port (embedded: FEMM's IPC server port;
                        client: the port to connect on). Default 48015.

Examples:
  ./run-py.py examples/hello_mpy.py        # embedded MicroPython
  ./run-py.py examples/hello.py            # client mode (has `import femm`)
  ./run-py.py -g -i                        # FEMM GUI + Python REPL
"""
import argparse, os, re, runpy, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "femm5", "bin")

ap = argparse.ArgumentParser(add_help=True)
mode = ap.add_mutually_exclusive_group()
mode.add_argument("--embedded", action="store_true")
mode.add_argument("--client", action="store_true")
ap.add_argument("-g", "--gui", action="store_true")
ap.add_argument("-i", "--interactive", action="store_true")
ap.add_argument("-p", "--port", type=int, default=48015)
ap.add_argument("script", nargs="?")
ap.add_argument("args", nargs=argparse.REMAINDER)
a = ap.parse_args()

if not a.script and not (a.interactive and a.embedded):
    ap.exit(2, "error: script.py is required (or --embedded --interactive for a REPL)")

client = a.client or (not a.embedded and a.script
                      and re.search(r"^[ \t]*(import femm\b|from femm\b)",
                                    open(a.script, encoding="utf-8", errors="replace").read(4096),
                                    re.MULTILINE) is not None)

env = dict(os.environ, WINEPREFIX=os.path.join(HERE, "wineprefix"))

if not client:
    # Embedded MicroPython: FEMM itself runs the script; we just exec it under Wine.
    exe = "femm_gui.exe" if a.gui else "femm_headless.exe"
    cmd = ["wine", os.path.join(BIN, exe), "--port", str(a.port)]
    cmd += ["-i"] if a.interactive else ["-run", a.script]
    if a.script:
        cmd.append(a.script)  # with -i, FEMM runs the script first, then the REPL
    sys.exit(subprocess.call(cmd + a.args, env=env))

# Client mode: pyfemm from native Python against a Wine-hosted FEMM server.
sys.path.insert(0, os.path.join(HERE, "femm5", "pyfemm"))
import femm  # noqa: E402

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
