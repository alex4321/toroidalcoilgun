"""python -m coilsim configs/toy2.json [--out runs/toy2] [--frames] [--no-viz]"""
import argparse
import os

from .api import simulate

ap = argparse.ArgumentParser(prog="coilsim")
ap.add_argument("config")
ap.add_argument("--out", help="output directory (default runs/<config name>)")
ap.add_argument("--frames", action="store_true", help="also write every frame as a PNG")
ap.add_argument("--no-viz", action="store_true")
a = ap.parse_args()
out = a.out or os.path.join("runs", os.path.splitext(os.path.basename(a.config))[0])
simulate(a.config, out, visualize=not a.no_viz,
         frames_dir=os.path.join(out, "frames") if a.frames else None)
