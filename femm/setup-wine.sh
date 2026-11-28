#!/usr/bin/env bash
# Set up a local Wine prefix for FEMM and install the FEMM 5 Windows installer into it.
# - Wine prefix is created inside this directory (./wineprefix) if it does not exist.
# - The installer runs in silent mode (it is an Inno Setup installer).
# Re-running is safe: existing prefix and existing install are skipped.
set -euo pipefail

FEMM_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

INSTALLER="femm-5.0.20261112-1157.exe"
INSTALLER_PATH="$FEMM_DIR/$INSTALLER"
# SHA-256 published at https://www.femm.info/doku/doku.php?id=download5#download
EXPECTED_SHA256="540ba8e45fd56dba61be696a43fd1a80989969d50562a9a46f9aab9b152085d4"

export WINEPREFIX="$FEMM_DIR/wineprefix"
WIN_INSTALL_DIR='C:\femm5'                       # staging dir inside the prefix
UNIX_INSTALL_DIR="$WINEPREFIX/drive_c/femm5"     # same place, from the Linux side
FEMM5_DIR="$FEMM_DIR/femm5"                      # where the tree ends up (kept, .gitignore'd)

command -v wine >/dev/null 2>&1 || { echo "error: wine not found in PATH" >&2; exit 1; }
[[ -f "$INSTALLER_PATH" ]] || {
    echo "error: installer not found: $INSTALLER_PATH" >&2
    echo "       download it — see README.md for the official link and checksum." >&2
    exit 1
}

# Verify the installer against the published checksum.
actual_sha256="$(sha256sum "$INSTALLER_PATH" | awk '{print $1}')"
if [[ "$actual_sha256" != "$EXPECTED_SHA256" ]]; then
    echo "error: SHA-256 mismatch for $INSTALLER" >&2
    echo "       got:      $actual_sha256" >&2
    echo "       expected: $EXPECTED_SHA256" >&2
    exit 1
fi

# 1. Create the Wine prefix (inside ./femm) if it does not exist yet.
if [[ ! -d "$WINEPREFIX" ]]; then
    echo "Creating Wine prefix in $WINEPREFIX ..."
    wineboot -u
else
    echo "Wine prefix already exists: $WINEPREFIX"
fi

# 2. Install silently (Inno Setup flags; // stops Wine from rewriting the
#    /flags into Unix paths), then extract the tree out of the prefix into ./femm5.
if [[ -d "$FEMM5_DIR" ]]; then
    echo "FEMM already extracted at $FEMM5_DIR — skipping install."
else
    if [[ ! -d "$UNIX_INSTALL_DIR" ]]; then
        echo "Installing $INSTALLER silently into $WIN_INSTALL_DIR ..."
        wine "$INSTALLER_PATH" //VERYSILENT //SUPPRESSMSGBOXES //NORESTART //SP- "/DIR=$WIN_INSTALL_DIR"
    else
        echo "FEMM already staged at $UNIX_INSTALL_DIR — reusing it."
    fi
    [[ -x "$UNIX_INSTALL_DIR/bin/femm_gui.exe" ]] || {
        echo "error: expected $UNIX_INSTALL_DIR/bin/femm_gui.exe after install" >&2
        exit 1
    }
    echo "Extracting to $FEMM5_DIR ..."
    mv "$UNIX_INSTALL_DIR" "$FEMM5_DIR"
fi

# The installer leaves FEMM_DIR=C:\femm5\bin in the prefix registry
# (HKCU\Environment), and Wine layers registry env vars OVER inherited ones —
# so an exported FEMM_DIR from the shell cannot override it. Rewrite the
# value to the extracted bin\ so femm.lua can spawn its server.
wine reg add 'HKCU\Environment' /v FEMM_DIR /d "$(winepath -w "$FEMM5_DIR/bin")" /f >/dev/null

echo
echo "Done. Run Lua scripts with ./run-lua.sh, e.g.:"
echo "  ./run-lua.sh examples/hello.lua"
