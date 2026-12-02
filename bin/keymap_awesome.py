#!/usr/bin/env python3
"""Convert an awesomewm rc.lua into keymap-drawer input.

This is a parser module for keymap-drawer (https://github.com/caksoylar/keymap-drawer).
It reads the awesomewm key bindings and can write:

    docs/keymaps/awesome.keymap.yaml  -- keymap-drawer layers
    docs/keymaps/keymap-layout.json   -- QMK-style 60% physical layout

Bindings that do not have a key on the 60% layout (media, Print, mouse
buttons) are parsed but omitted from the rendered layers.

Run this from the repository root after changing rc.lua:

    bin/keymap_awesome.py
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_RC = ROOT / "common" / "dotfiles" / "dot_config" / "awesome" / "rc.lua"
DEFAULT_KEYMAP = ROOT / "docs" / "keymaps" / "awesome.keymap.yaml"
DEFAULT_LAYOUT = ROOT / "docs" / "keymaps" / "keymap-layout.json"

MODIFIER_ORDER = ["Super", "Ctrl", "Alt", "Shift"]
MODIFIER_KEYS = {
    "Super": ("lmet",),
    "Ctrl": ("lctl",),
    "Alt": ("lalt",),
    "Shift": ("lsft",),
}
HELD_LABELS = {
    "lmet": "Super",
    "rmet": "Super",
    "lctl": "Ctrl",
    "rctl": "Ctrl",
    "lalt": "Alt",
    "ralt": "Alt",
    "lsft": "Shift",
    "rsft": "Shift",
}
MODIFIER_NAMES = {
    "modkey": "Super",
    "Mod4": "Super",
    "Super": "Super",
    "Mod1": "Alt",
    "Alt": "Alt",
    "Shift": "Shift",
    "Control": "Ctrl",
    "Ctrl": "Ctrl",
}
AWESOME_KEY_ALIASES = {
    "Return": "enter",
    "Escape": "esc",
    "space": "spc",
    "Tab": "tab",
    "Left": "lft",
    "Right": "rght",
    "Up": "up",
    "Down": "down",
}
@dataclass(frozen=True)
class KeyPos:
    name: str
    x: float
    y: float
    w: float = 1.0
    h: float = 1.0


def build_positions() -> list[KeyPos]:
    positions: list[KeyPos] = []

    number_row = ["grv", *"1234567890", "-", "="]
    positions += [KeyPos(name, i, 0) for i, name in enumerate(number_row)]
    positions.append(KeyPos("bspc", 13, 0, 2))

    positions.append(KeyPos("tab", 0, 1, 1.5))
    positions += [KeyPos(name, 1.5 + i, 1) for i, name in enumerate("qwertyuiop")]
    positions += [KeyPos("[", 11.5, 1), KeyPos("]", 12.5, 1), KeyPos("\\", 13.5, 1, 1.5)]

    positions.append(KeyPos("caps", 0, 2, 1.75))
    positions += [KeyPos(name, 1.75 + i, 2) for i, name in enumerate("asdfghjkl;'")]
    positions.append(KeyPos("enter", 12.75, 2, 2.25))

    positions.append(KeyPos("lsft", 0, 3, 2.25))
    positions += [KeyPos(name, 2.25 + i, 3) for i, name in enumerate("zxcvbnm,./")]
    positions.append(KeyPos("rsft", 12.25, 3, 2.75))

    positions += [
        KeyPos("lctl", 0, 4, 1.25),
        KeyPos("lmet", 1.25, 4, 1.25),
        KeyPos("lalt", 2.5, 4, 1.25),
        KeyPos("spc", 3.75, 4, 6.25),
        KeyPos("ralt", 10, 4, 1.25),
        KeyPos("rmet", 11.25, 4, 1.25),
        KeyPos("menu", 12.5, 4, 1.25),
        KeyPos("rctl", 13.75, 4, 1.25),
    ]

    return positions


POSITIONS = build_positions()


def extract_calls(text: str, name: str):
    index = 0
    needle = name + "("
    while True:
        start = text.find(needle, index)
        if start == -1:
            return
        position = start + len(needle)
        depth = 1
        in_string = False
        escaped = False
        while position < len(text) and depth:
            char = text[position]
            if in_string:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    in_string = False
            elif char == '"':
                in_string = True
            elif char in "({[":
                depth += 1
            elif char in ")}]":
                depth -= 1
            position += 1
        yield text[start + len(needle) : position - 1]
        index = position


def split_args(text: str) -> list[str]:
    args = []
    current = []
    depth = 0
    in_string = False
    escaped = False
    for char in text:
        if in_string:
            current.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
            current.append(char)
        elif char in "({[":
            depth += 1
            current.append(char)
        elif char in ")}]":
            depth -= 1
            current.append(char)
        elif char == "," and depth == 0:
            args.append("".join(current).strip())
            current = []
        else:
            current.append(char)
    if current or text.strip():
        args.append("".join(current).strip())
    return args


def parse_modifiers(text: str) -> frozenset[str]:
    modifiers = set()
    for quoted, bare in re.findall(r'"([^"]+)"|([A-Za-z_]\w*)', text):
        name = quoted or bare
        if name in MODIFIER_NAMES:
            modifiers.add(MODIFIER_NAMES[name])
    return frozenset(modifiers)


def parse_literal_string(text: str):
    match = re.match(r'^\s*"([^"]*)"\s*$', text)
    return match.group(1) if match else None



SHORT_DESCRIPTIONS = {
    "brightness down": "bright down",
    "brightness up": "bright up",
    "calculator": "calc",
    "decrease master width factor": "master narrower",
    "decrease the number of columns": "fewer columns",
    "decrease the number of master clients": "fewer masters",
    "decrease window gap": "gap tighter",
    "focus next by index": "next client",
    "focus previous by index": "prev client",
    "focus the next screen": "next screen",
    "focus the previous screen": "prev screen",
    "increase master width factor": "master wider",
    "increase the number of columns": "more columns",
    "increase the number of master clients": "more masters",
    "increase window gap": "gap wider",
    "jump to urgent client": "urgent client",
    "move focused client to next screen": "client next screen",
    "move focused client to next tag": "client next tag",
    "move focused client to previous screen": "client prev screen",
    "move focused client to previous tag": "client prev tag",
    "move to master": "to master",
    "onscreen keyboard": "onscreen kbd",
    "open a terminal": "terminal",
    "previous client": "prev client",
    "run shell prompt": "shell prompt",
    "screenshot": "shot",
    "screenshot area": "shot area",
    "select next": "next layout",
    "select previous": "prev layout",
    "swap with next client by index": "swap next",
    "swap with previous client by index": "swap prev",
    "toggle floating": "float",
    "toggle fullscreen": "full scr",
    "toggle window borders": "toggle borders",
    "turn off screens": "screens off",
    "view next": "next tag",
    "view previous": "prev tag",
    "volume down": "vol down",
    "volume up": "vol up",
    "window overview": "overview",
}


def fit_description(description: str) -> str:
    description = SHORT_DESCRIPTIONS.get(description, description)
    words = description.split()
    if len(words) > 3:
        words = words[:3]
    return " ".join(words)


def describe_action(action: str, key: str) -> str:
    checks = [
        ("awful.tag.viewprev", "previous tag"),
        ("awful.tag.viewnext", "next tag"),
        ("history.restore", "tag history"),
        ("awful.client.focus.byidx(1)", "next client"),
        ("awful.client.focus.byidx( 1)", "next client"),
        ("awful.client.focus.byidx(-1)", "previous client"),
        ("xbacklight -dec", "brightness down"),
        ("xbacklight -inc", "brightness up"),
        ("set-sink-volume 0 +5%", "volume up"),
        ("set-sink-volume 0 -5%", "volume down"),
        ("set-sink-mute 0 toggle", "mute"),
        ("scrot --select", "screenshot area"),
        ("scrot", "screenshot"),
        ("awful.client.restore", "restore minimized"),
        ("toggle_window_borders", "toggle borders"),
        ("awful.spawn(terminal)", "terminal"),
        ("my_run", "run prompt"),
        ('spawn(" rofi', "run shell prompt"),
        ('spawn("firefox")', "firefox"),
        ('spawn("skippy_paging")', "window overview"),
        ('spawn("calculator_toggle")', "calculator"),
        ('spawn("onboard_toggle")', "onscreen keyboard"),
        ('spawn("screens_off")', "turn off screens"),
        ("awesome.restart", "reload awesome"),
        ("awesome.quit", "quit awesome"),
        ("move_focused_client_to_relative_tag(-1)", "move client to previous tag"),
        ("move_focused_client_to_relative_tag( 1)", "move client to next tag"),
        ("move_focused_client_to_relative_screen( 1)", "move client to next screen"),
        ("move_focused_client_to_relative_screen(-1)", "move client to previous screen"),
        ("awful.tag.incmwfact( 0.05)", "increase master width"),
        ("awful.tag.incmwfact(-0.05)", "decrease master width"),
        ("awful.tag.incncol( 1", "increase columns"),
        ("awful.tag.incncol(-1", "decrease columns"),
        ("awful.tag.incnmaster( 1", "increase master clients"),
        ("awful.tag.incnmaster(-1", "decrease master clients"),
        ("awful.layout.inc( 1)", "next layout"),
        ("awful.layout.inc(-1)", "previous layout"),
        ("beautiful.useless_gap + 2", "increase window gap"),
        ("beautiful.useless_gap - 2", "decrease window gap"),
        ("awful.client.floating.toggle", "toggle floating"),
        ("awful.client.getmaster", "move to master"),
        ("c:move_to_screen", "move to screen"),
        ("c.ontop = not c.ontop", "toggle keep on top"),
        ("c.minimized = true", "minimize"),
        ("c.maximized = not c.maximized", "(un)maximize"),
        ("maximized_vertical", "(un)maximize vertically"),
        ("maximized_horizontal", "(un)maximize horizontally"),
        ("c.fullscreen = not c.fullscreen", "toggle fullscreen"),
        ("c:kill()", "close"),
        ("awful.client.urgent.jumpto", "jump to urgent client"),
        ("awful.screen.focus_relative( 1)", "focus next screen"),
        ("awful.screen.focus_relative(-1)", "focus previous screen"),
        ("awful.client.swap.byidx( 1)", "swap with next client"),
        ("awful.client.swap.byidx(-1)", "swap with previous client"),
    ]
    for needle, label in checks:
        if needle in action:
            return label
    key_labels = {
        "XF86MonBrightnessDown": "brightness down",
        "XF86MonBrightnessUp": "brightness up",
        "XF86AudioRaiseVolume": "volume up",
        "XF86AudioLowerVolume": "volume down",
        "XF86AudioMute": "mute",
        "Print": "screenshot",
        "#201": "calculator",
        "#202": "onscreen keyboard",
    }
    return key_labels.get(key, key)


def parse_awful_bindings(path: Path) -> list[tuple[frozenset[str], str, str]]:
    text = path.read_text()
    bindings = []
    for call in extract_calls(text, "awful.key"):
        args = split_args(call)
        if len(args) < 3:
            continue
        key = parse_literal_string(args[1])
        if key is None:
            continue
        modifiers = parse_modifiers(args[0])
        description = None
        for arg in args[1:]:
            match = re.search(r'description\s*=\s*"([^"]*)"', arg)
            if match:
                description = match.group(1)
                break
        if description is None:
            description = describe_action(args[2], key)
        bindings.append((modifiers, key, fit_description(description)))
    return bindings


def modifiers_label(modifiers: frozenset[str]) -> str:
    parts = [name for name in MODIFIER_ORDER if name in modifiers]
    return "+".join(parts) if parts else "Media"



def group_bindings(bindings):
    groups: dict[frozenset[str], dict[str, list[str]]] = {}
    for modifiers, key, description in bindings:
        token = AWESOME_KEY_ALIASES.get(key, key)
        groups.setdefault(modifiers, {}).setdefault(token, []).append(description)
    return groups


def has_visible_binding(group: dict[str, list[str]]) -> bool:
    return any(position.name in group for position in POSITIONS)


def layer_for(group: dict[str, list[str]], modifiers: frozenset[str]) -> list:
    held = {
        key
        for modifier in modifiers
        for key in MODIFIER_KEYS.get(modifier, ())
    }
    layer = []
    for position in POSITIONS:
        descriptions = group.get(position.name)
        if position.name in held and descriptions:
            layer.append(
                {"t": " / ".join(descriptions), "type": "modified held"}
            )
        elif position.name in held:
            layer.append({"t": HELD_LABELS[position.name], "type": "held"})
        elif descriptions:
            layer.append(
                {"t": " / ".join(descriptions), "type": "modified"}
            )
        else:
            layer.append("")
    return layer


def yaml_scalar(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def dump_keymap(keymap: dict, layout_path: str) -> str:
    lines = [
        "layout:",
        f"  qmk_info_json: {yaml_scalar(layout_path)}",
        "draw_config:",
        "  dark_mode: true",
        "  key_h: 64",
        "  svg_extra_style: |",
        "    rect.modified { fill: #243f66; stroke: #7aa2f7; stroke-width: 1.5; }",
        "    rect.held { fill: #7f2a3a; stroke: #ff8ea0; stroke-width: 1.5; }",
        "    text.key.tap { font-size: 12px; }",
        "layers:",
    ]
    for name, layer in keymap.items():
        lines.append(f"  {name}:")
        for key in layer:
            if isinstance(key, dict):
                lines.append("  - " + json.dumps(key, ensure_ascii=False))
            else:
                lines.append("  - " + yaml_scalar(key))
    return "\n".join(lines) + "\n"


def dump_layout() -> dict:
    return {
        "keyboard_name": "awesomewm",
        "layouts": {
            "LAYOUT_awesomewm": {
                "layout": [
                    {"x": key.x, "y": key.y, "w": key.w, "h": key.h}
                    for key in POSITIONS
                ]
            }
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rc", type=Path, default=DEFAULT_RC, help="awesomewm rc.lua")
    parser.add_argument(
        "--keymap", type=Path, default=DEFAULT_KEYMAP, help="output keymap YAML"
    )
    parser.add_argument(
        "--layout", type=Path, default=DEFAULT_LAYOUT, help="output QMK layout JSON"
    )
    args = parser.parse_args()

    groups = group_bindings(parse_awful_bindings(args.rc))
    keymap: dict[str, list] = {}
    for modifiers in [
        frozenset({"Super"}),
        frozenset({"Super", "Shift"}),
        frozenset({"Super", "Ctrl"}),
        frozenset({"Super", "Ctrl", "Shift"}),
        frozenset({"Alt"}),
        frozenset({"Alt", "Shift"}),
        frozenset({"Shift"}),
        frozenset(),
    ]:
        group = groups.get(modifiers)
        if not group:
            continue
        layer = layer_for(group)
        if any(layer):
            keymap[modifiers_label(modifiers)] = layer

    args.keymap.parent.mkdir(parents=True, exist_ok=True)
    args.layout.parent.mkdir(parents=True, exist_ok=True)
    try:
        layout_path = args.layout.relative_to(ROOT).as_posix()
    except ValueError:
        layout_path = args.layout.as_posix()
    args.keymap.write_text(dump_keymap(keymap, layout_path))
    args.layout.write_text(json.dumps(dump_layout(), indent=2) + "\n")

    print(f"wrote {args.keymap.relative_to(ROOT)}")
    print(f"wrote {args.layout.relative_to(ROOT)}")
    print("draw with:")
    print(
        "  nix run nixpkgs#keymap-drawer -- draw "
        f"{args.keymap.relative_to(ROOT)} -j {layout_path} -o /tmp/awesome.svg"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
