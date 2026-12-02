#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

open_browser=1
theme=dark

for argument in "$@"; do
  case "$argument" in
    --dark) theme=dark ;;
    --light) theme=light ;;
    --no-open) open_browser=0 ;;
    -h|--help)
      echo "usage: $0 [--dark|--light] [--no-open]"
      exit 0
      ;;
    *)
      echo "unknown option: $argument" >&2
      exit 2
      ;;
  esac
done

supports_theme=0
if [[ -n "${GRIP:-}" ]]; then
  read -r -a grip_cmd <<< "$GRIP"
  if "${grip_cmd[@]}" --help 2>/dev/null | grep -q -- '--theme'; then
    supports_theme=1
  fi
elif command -v nix >/dev/null 2>&1; then
  grip_cmd=(nix run .#grip-master --)
  supports_theme=1
elif command -v grip >/dev/null 2>&1; then
  grip_cmd=(grip)
  if grip --help 2>/dev/null | grep -q -- '--theme'; then
    supports_theme=1
  fi
else
  echo "error: grip not found (install nix or python grip)" >&2
  exit 1
fi

arguments=(README.md localhost:6419)
if (( supports_theme )); then
  arguments=(--theme "$theme" "${arguments[@]}")
elif [[ "$theme" == "dark" ]]; then
  echo "warning: this grip does not support dark mode; using light" >&2
fi
if (( open_browser )); then
  arguments=(--browser "${arguments[@]}")
fi

exec "${grip_cmd[@]}" "${arguments[@]}"
