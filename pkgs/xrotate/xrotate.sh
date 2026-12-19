#!/usr/bin/env bash
set -euo pipefail

TRANSFORM='Coordinate Transformation Matrix'

usage() {
    cat <<'EOF'
Usage: xrotate [OPTIONS] [normal|left|right|inverted|cw|ccw|flip]

  -a, --absolute ORIENTATION   Rotate to normal, left, right, or inverted
  -r, --relative DIRECTION     Rotate relative to current: cw, ccw, or flip
  -l, --list                   List available input devices
  -i, --input DEVICE           Input device to rotate (repeatable; default: auto)
  -m, --mirrored_on ROTATIONS  Comma-separated rotations where the preceding
                               input should be mirrored
  -h, --help                   Show this help

Without --input, touchscreens, touchpads, and pens are detected automatically.
EOF
}

list_devices() {
    xinput list --name-only
}

default_devices() {
    xinput list --name-only 2>/dev/null \
        | grep -Ei 'touch|touchpad|trackpad|trackpoint|wacom|pen|stylus|synaptics|glidepoint' \
        || true
}

find_display() {
    local display
    display=$(xrandr --current | awk '/ connected primary/ { print $1; exit }')
    if [ -z "$display" ]; then
        display=$(xrandr --current | awk '/ connected/ { print $1; exit }')
    fi
    if [ -z "$display" ]; then
        echo "xrotate: no connected display found" >&2
        return 1
    fi
    printf '%s\n' "$display"
}

current_rotation() {
    local display=$1
    xrandr --query --verbose 2>/dev/null | awk -v d="$display" '
        $1 == d {
            for (i = 2; i <= NF; i++) {
                if ($i == "normal" || $i == "left" || $i == "right" || $i == "inverted") {
                    print $i
                    exit
                }
            }
        }'
}

transform_for() {
    case "$1" in
        normal)   echo "1 0 0 0 1 0 0 0 1" ;;
        inverted) echo "-1 0 1 0 -1 1 0 0 1" ;;
        left)     echo "0 -1 1 1 0 0 0 0 1" ;;
        right)    echo "0 1 0 -1 0 1 0 0 1" ;;
        *)
            echo "xrotate: invalid rotation '$1'" >&2
            return 1
            ;;
    esac
}

# Mirrored inputs for using the touchpad on the back of a 2 in 1 laptop.
# https://en.wikipedia.org/wiki/Transformation_matrix#Affine_transformations
mirrored_transform_for() {
    case "$1" in
        left)  echo "0 1 0 1 0 0 0 0 1" ;;
        right) echo "0 -1 1 -1 0 1 0 0 1" ;;
        *)     transform_for "$1" ;;
    esac
}

relative_rotation() {
    case "$1:$2" in
        normal:cw|left:flip|inverted:ccw)    echo right ;;
        inverted:cw|right:flip|normal:ccw)   echo left ;;
        right:cw|normal:flip|left:ccw)       echo inverted ;;
        left:cw|inverted:flip|right:ccw)     echo normal ;;
        *)
            echo "xrotate: invalid direction '$2' for rotation '$1'" >&2
            return 1
            ;;
    esac
}

is_mirrored() {
    case ",$1," in
        *",$2,"*) return 0 ;;
        *) return 1 ;;
    esac
}

set_transform() {
    local device=$1
    local matrix=$2
    # shellcheck disable=SC2086
    xinput set-prop "$device" "$TRANSFORM" $matrix 2>/dev/null || true
}

orientation=""
direction=""
explicit_inputs=false
declare -a devices=()
declare -a mirrors=()
declare -a positionals=()

add_device() {
    devices+=("$1")
    mirrors+=("")
}

set_mirror() {
    if [ "${#devices[@]}" -eq 0 ]; then
        echo "xrotate: --mirrored_on must follow --input" >&2
        exit 2
    fi
    mirrors[$((${#devices[@]} - 1))]=$1
}

while [ "$#" -gt 0 ]; do
    case "$1" in
        -h|--help)
            usage
            exit 0
            ;;
        -l|--list)
            list_devices
            exit 0
            ;;
        -a|--absolute)
            [ "$#" -ge 2 ] || { echo "xrotate: $1 requires an argument" >&2; exit 2; }
            orientation=$2
            shift 2
            ;;
        --absolute=*)
            orientation=${1#*=}
            shift
            ;;
        -r|--relative)
            [ "$#" -ge 2 ] || { echo "xrotate: $1 requires an argument" >&2; exit 2; }
            direction=$2
            shift 2
            ;;
        --relative=*)
            direction=${1#*=}
            shift
            ;;
        -i|--input)
            [ "$#" -ge 2 ] || { echo "xrotate: $1 requires an argument" >&2; exit 2; }
            add_device "$2"
            explicit_inputs=true
            shift 2
            ;;
        --input=*)
            add_device "${1#*=}"
            explicit_inputs=true
            shift
            ;;
        -m|--mirrored_on)
            [ "$#" -ge 2 ] || { echo "xrotate: $1 requires an argument" >&2; exit 2; }
            set_mirror "$2"
            shift 2
            ;;
        --mirrored_on=*)
            set_mirror "${1#*=}"
            shift
            ;;
        --)
            shift
            while [ "$#" -gt 0 ]; do
                positionals+=("$1")
                shift
            done
            ;;
        -*)
            echo "xrotate: unknown option '$1'" >&2
            usage >&2
            exit 2
            ;;
        *)
            positionals+=("$1")
            shift
            ;;
    esac
done

if [ "${#positionals[@]}" -gt 1 ]; then
    echo "xrotate: too many arguments" >&2
    exit 2
fi

if [ "${#positionals[@]}" -eq 1 ]; then
    if [ -n "$orientation$direction" ]; then
        echo "xrotate: specify either an absolute/relative option or a positional rotation, not both" >&2
        exit 2
    fi
    case "${positionals[0]}" in
        normal|left|right|inverted) orientation=${positionals[0]} ;;
        cw|ccw|flip)                direction=${positionals[0]} ;;
        *)
            echo "xrotate: invalid rotation '${positionals[0]}'" >&2
            exit 2
            ;;
    esac
fi

if [ -z "$orientation" ] && [ -z "$direction" ]; then
    usage >&2
    exit 2
fi

display=$(find_display)
current=$(current_rotation "$display")
if [ -z "$current" ]; then
    echo "xrotate: could not determine current rotation for $display" >&2
    exit 1
fi

if [ -n "$direction" ]; then
    target=$(relative_rotation "$current" "$direction")
else
    target=$orientation
fi

# Validate before changing anything.
transform_for "$target" >/dev/null

xrandr --output "$display" --rotate "$target"

if [ "$explicit_inputs" = false ]; then
    while IFS= read -r device; do
        [ -n "$device" ] || continue
        add_device "$device"
        # Preserve mirrored touchpad behavior for back-mounted 2-in-1 touchpads.
        if printf '%s' "$device" | grep -qi "touchpad"; then
            mirrors[$((${#devices[@]} - 1))]="left,right"
        fi
    done < <(default_devices)
fi

for i in "${!devices[@]}"; do
    device=${devices[$i]}
    mirror_list=${mirrors[$i]:-}
    if [ -n "$mirror_list" ] && is_mirrored "$mirror_list" "$target"; then
        matrix=$(mirrored_transform_for "$target")
    else
        matrix=$(transform_for "$target")
    fi
    set_transform "$device" "$matrix"
done

# Restart awesome so the wibar can move to the new edge. Must run after the
# input transforms so touchscreens do not lose their mapping.
if command -v awesome-client >/dev/null 2>&1 && pgrep -x awesome >/dev/null 2>&1; then
    echo 'awesome.restart()' | awesome-client >/dev/null 2>&1 || true
fi

if command -v wallpaper_set >/dev/null 2>&1; then
    wallpaper_set >/dev/null 2>&1 || true
fi
