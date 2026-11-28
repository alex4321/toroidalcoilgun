# FEMM via Wine

FEMM 5 (the Windows build) is run locally under Wine. Everything stays inside this directory.

## Setup

```bash
./setup-wine.sh
```

The script:

1. Creates a private Wine prefix at `./wineprefix` (if it does not exist).
2. Verifies the installer's SHA-256 against the published one.
3. Runs the installer **silently** (it is an Inno Setup installer, so
   `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART`) into `C:\femm5` inside the prefix,
   i.e. `./wineprefix/drive_c/femm5`.

Re-running the script is safe — prefix and install are skipped if already present.

## Run FEMM

FEMM 5 installs its binaries into `bin/` under the install dir:

```bash
# GUI
WINEPREFIX="$PWD/wineprefix" wine 'C:\femm5\bin\femm_gui.exe'
# Headless solver / scripting host
WINEPREFIX="$PWD/wineprefix" wine 'C:\femm5\bin\femm_headless.exe'
# Lua 4 REPL (backward-compatible scripting)
WINEPREFIX="$PWD/wineprefix" wine 'C:\femm5\bin\lua4.exe'
```

## The installer binary

`femm-5.0.20261112-1157.exe` is **not tracked in git** — it is the official Windows
installer downloaded from the FEMM site:

- Download page: <https://www.femm.info/doku/doku.php?id=download5#download>
- Direct download: <https://www.femm.info/doku/lib/exe/fetch.php?media=femm-qt:dist:femm-5.0.20261112-1157.exe>
- SHA-256 (as published on that page, verified by `setup-wine.sh`):
  `540ba8e45fd56dba61be696a43fd1a80989969d50562a9a46f9aab9b152085d4`

If the file is missing, download it into this directory and re-run `./setup-wine.sh`.

## Documentation

Full Markdown conversions of all FEMM 5 PDFs (user's manual, femm-lua, OctaveFEMM, file
formats, material data) are in [`docs/`](docs/README.md). Start with the index there.

## Scripting — we use MicroPython (decision 2026-11-28)

FEMM 5 embeds **MicroPython**; it is the engine's native scripting language and what
the user manual documents (Ch.3, `femm/docs/manual.md`). This project standardizes on it.

### Embedded mode (primary): script runs *inside* FEMM

```bash
WINEPREFIX="$PWD/wineprefix" wine femm5/bin/femm_headless.exe -run examples/hello.py [args...]
# GUI equivalent: wine femm5/bin/femm_gui.exe -run script.py
# interactive:   wine femm5/bin/femm_headless.exe -i   (Python REPL)
```

- Inside the script the manual's commands (`newdocument`, `mi_addmaterial`, `mi_analyze`,
  `mo_getpointvalues` …) are plain **global functions** — no imports, no `femm.` prefix.
- `print()` goes to the wine console (it can appear after the engine's "Script complete"
  line — output buffering, harmless).
- Exit code: 0 on success, 1 if the script raises. Unix paths are accepted as arguments.
- `--port N` still opens the TCP IPC server, so an embedded script can also be poked
  externally.

### External mode (keep for native-side analysis): pyfemm over TCP

`./run-py.py examples/hello.py` — native Linux Python + `femm5/pyfemm/femm.py`, talking to
a Wine-hosted `femm_headlessw` over TCP. Use when the *client* side needs real Python
libraries (numpy, matplotlib) around the FEMM calls. Same command names as Ch.3 except they
arrive as `femm.<name>`; the runner starts the session, so scripts must not call
`femm.openfemm()`. `examples/hello.py` (external) and `examples/hello.lua` agree to the
last digit.

### Lua (legacy): see `run-lua.sh` — kept for FEMM 4.2 compatibility only

