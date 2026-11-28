#!/usr/bin/env bash
# Run a FEMM Lua 4 script (the FEMM 5 bundled interpreter + femm.lua IPC binding) under Wine.
#
# Usage:   ./run-lua.sh [-g|--gui] [-p PORT] <script.lua> [script args...]
#
#   default      run headless (femm_headlessw, no window)
#   -g, --gui    drive the femm_gui window instead
#   -p, --port   TCP port for the FEMM IPC connection (default 48015) —
#                give each concurrent run its own port
#
# Creates the Wine prefix (./wineprefix) if none exists; expects the extracted
# FEMM tree at ./femm5 (created by ./setup-wine.sh).
set -euo pipefail

FEMM_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BIN="$FEMM_DIR/femm5/bin"
export WINEPREFIX="$FEMM_DIR/wineprefix"

MODE=1            # openfemm(1)=headless femm_headlessw, openfemm(0)=GUI
SETPORT=""

usage() {
    echo "usage: ${0##*/} [-g|--gui] [-p PORT] <script.lua> [args...]" >&2
    exit 2
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        -g|--gui) MODE=0; shift ;;
        -p|--port) [[ $# -ge 2 && "$2" =~ ^[0-9]+$ ]] || usage
                   SETPORT="_femm_port=$2; "; shift 2 ;;
        -h|--help) usage ;;
        -*) usage ;;
        *) break ;;
    esac
done
[[ $# -ge 1 ]] || usage

SCRIPT="$1"; shift
[[ -f "$SCRIPT" ]] || { echo "error: script not found: $SCRIPT" >&2; exit 1; }
[[ -x "$BIN/lua4.exe" && -f "$BIN/femm.lua" ]] || {
    echo "error: FEMM not extracted at $FEMM_DIR/femm5 — run ./setup-wine.sh first" >&2
    exit 1
}

command -v wine >/dev/null 2>&1 || { echo "error: wine not found in PATH" >&2; exit 1; }

if [[ ! -d "$WINEPREFIX" ]]; then
    echo "Creating Wine prefix in $WINEPREFIX ..."
    wineboot -u
fi

# FEMM_DIR (where femm.lua spawns femm_headlessw from) is set in the prefix
# registry by ./setup-wine.sh — Wine layers registry env vars over exported
# ones, so exporting it here would have no effect.
# femm.lua must be dofile'd by the Windows process, so give it a Windows path.
WIN_FEMMLUA="$(winepath -w "$BIN/femm.lua")"
PREAMBLE="dofile([[$WIN_FEMMLUA]]); ${SETPORT}openfemm($MODE)"

exec wine "$BIN/lua4.exe" -e "$PREAMBLE" -f "$SCRIPT" "$@"
