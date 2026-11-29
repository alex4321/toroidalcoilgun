# AGENTS.md — Coilgun Project

## What this project is

Design and modeling of a **coilgun accelerator**: a **toroidal**, **low-current**, **low-voltage**
coilgun. The core physics/magnetic modeling is done in **FEMM** (Finite Element Method Magnetics).

## Notes

When reading Markdown documents with images included or Mermaid diagrams - read both document + images.

## Ground rules for agents

- **Modeling tool:** FEMM. Magnetic models (axisymmetric or planar) are authored as `.fem` files;
  treat them as source, not build artifacts.
- **Design intent:** toroidal geometry, deliberately operated at **low current** and **low voltage**.
  Do not introduce high-voltage/high-current assumptions into models or scripts without a stated reason.
- **Languages (decision 2026-11-28: MicroPython is primary, not Lua):**
  - **MicroPython is the primary scripting language** — FEMM 5's embedded engine. Scripts run
    *inside* FEMM via `femm/run-py.py script.py` (commands from manual Ch.3 are global
    functions; no imports). Details in [femm/README.md](femm/README.md).
    The command reference is [manual Ch.3](femm/docs/manual.md); the full command vocabulary
    is enumerable from `femm5/mfiles/` (one `.m` per command).
  - **pyfemm (external Python client, over TCP)** — via `femm/run-py.py`, native Python talking
    to a Wine-hosted FEMM server. Use when the client side needs real Python libraries around
    FEMM calls.
  - **Lua 4 is legacy** — kept only for FEMM 4.2 compatibility, via the `femm-lua` launcher
    ([femm-lua.md](femm/docs/femm-lua.md), wrapper `femm/run-lua.sh`). Do not write new Lua;
    `run-lua.sh` exists and `examples/hello.lua` works, but prefer MicroPython.
    Lua 4 quirks if you must touch it: no `local function`, no `#` operator.
  - **Python for analysis** — Jupyter/notebooks for visualizing exported results (the
    `notebooks/` area); modeling scripts themselves stay in MicroPython per the above.
  - **Native Python for the shot simulator** (`coilsim/`, decision 2026-11-29) — it never runs
    inside FEMM: it calls FEMM (MicroPython `femm/coil_table.py`) only to build per-coil-type
    tables, then integrates circuits + mechanics itself. Uses numpy / matplotlib; tests with
    pytest. Design: [docs/femm.md](docs/femm.md).
- **Dependencies:** keep `requirements.txt` minimal; add entries only when actually used.
- **Docs:** markdown notes live in `docs/`; keep them updated when design decisions change.

## Layout

- `README.md` — project overview, current results, setup and how to run (keep it in sync)
- `docs/` — design notes and references (being filled in)
- `femm/` — FEMM models (`.fem`) and MicroPython scripts (`.py`) that set up and run them;
  legacy Lua (`.lua`) kept for 4.2 compatibility; runners: `run-lua.sh`, `run-py.py`
- `femm/docs/` — Markdown conversions of all FEMM 5 PDFs (manual, femm-lua, file formats,
  material data); index in `femm/docs/README.md`
- `notebooks/` — Jupyter (Python) analysis and visualization of exported FEMM results
- `coilsim/` — native-Python shot simulator; entry point `coilsim.api.simulate(config, out_dir)`
  or `python -m coilsim configs/<name>.json`
- `configs/` — shot configurations (JSON); `tests/` — pytest (`-m "not femm"` skips the
  FEMM integration test)
- `data/tables/` (FEMM table cache) and `runs/` (shot outputs) are generated, not tracked;
  selected result snapshots in `runs/` are force-added (`git add -f`), GIFs and records excluded

## Running

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest
.venv/bin/python -m coilsim.schedule configs/toy2.json   # rewrite the coil schedule from the position windows
.venv/bin/python -m coilsim configs/toy2.json     # → runs/toy2/: log.txt, records.csv, summary.json, summary.png, shot_constant.gif, shot_variable.gif
```

Write unit tests (pytest) for new physics before building on it.
