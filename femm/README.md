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

## Note on FEMM 5 scripting

FEMM 5 embeds **MicroPython** as its internal scripting language; a **Lua 4** REPL and
binding are included for backward compatibility with FEMM 4.2 Lua scripts. See
<https://www.femm.info/doku/doku.php?id=micropython> and the femm-lua notes linked from the
download page.
