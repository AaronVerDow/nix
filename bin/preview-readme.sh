#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

open_browser=1
if [[ "${1:-}" == "--no-open" ]]; then
  open_browser=0
fi

if [[ -n "${GRIP:-}" ]]; then
  read -r -a grip_cmd <<< "$GRIP"
elif command -v nix >/dev/null 2>&1; then
  grip_cmd=(nix run nixpkgs#python3Packages.grip --)
elif command -v grip >/dev/null 2>&1 && grip --version 2>/dev/null | grep -q '^Grip'; then
  grip_cmd=(grip)
else
  echo "error: grip not found (install python grip or nix)" >&2
  exit 1
fi

arguments=(README.md localhost:6419)
if (( open_browser )); then
  arguments=(--browser "${arguments[@]}")
fi

exec "${grip_cmd[@]}" "${arguments[@]}"
