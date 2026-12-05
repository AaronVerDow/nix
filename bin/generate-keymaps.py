#!/usr/bin/env python3
"""Generate keymap SVGs with keymap-drawer.

Parses the kanata and awesomewm configs, emits keymap-drawer YAML, and renders
every layer on a 60% ANSI layout. The rendered files are written to
docs/keymaps/ and a generated section in the repository README is replaced.

Run this after changing either config:

    bin/generate-keymaps.py
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path

from keymap_awesome import (
    POSITIONS,
    dump_keymap,
    dump_layout,
    group_bindings,
    has_visible_binding,
    layer_for,
    modifiers_label,
    parse_awful_bindings,
)

ROOT = Path(__file__).resolve().parent.parent
KANATA_DIR = ROOT / "modules" / "nixos" / "kanata"
KANATA_SRC = KANATA_DIR / "kanata.kbd"
KANATA_ALIASES = [
    KANATA_DIR / "kanata.kbd",
    KANATA_DIR / "external_alias.kbd",
    KANATA_DIR / "internal_alias.kbd",
    KANATA_DIR / "auto_run.kbd",
]
AWESOME_RC = ROOT / "common" / "dotfiles" / "dot_config" / "awesome" / "rc.lua"
OUT_DIR = ROOT / "docs" / "keymaps"
README = ROOT / "README.md"

README_START = "<!-- BEGIN GENERATED KEYMAPS -->"
README_END = "<!-- END GENERATED KEYMAPS -->"

KANATA_LAYERS = ["default", "vimnav"]
LAYER_NOTES = {
    "default": "Base layer. On internal keyboards Q/P form a chord for the disabled layer; external keyboards keep Q/P.",
    "vimnav": "Hold `;` (tap-hold) for vim-style navigation and editing.",
}

KEY_LABELS = {
    "esc": "Esc",
    "grv": "`",
    "bspc": "Bksp",
    "tab": "Tab",
    "caps": "Caps",
    "lsft": "Shift",
    "rsft": "Shift",
    "lctl": "Ctrl",
    "lmet": "Super",
    "lalt": "Alt",
    "ralt": "Alt",
    "rmet": "Alt",
    "menu": "Menu",
    "rctl": "Ctrl",
    "spc": "Space",
    "enter": "Enter",
    "up": "Up",
    "down": "Down",
    "lft": "Left",
    "rght": "Right",
    "end": "End",
    "home": "Home",
    "del": "Del",
    "ins": "Ins",
    "pgup": "PgUp",
    "pgdn": "PgDn",
    "nlk": "Num",
    "kp/": "/",
    "kp*": "*",
    "kp-": "-",
    "kp+": "+",
    "kprt": "Enter",
    "kp.": ".",
    "prtsc": "PrtSc",
}
for _letter in "abcdefghijklmnopqrstuvwxyz":
    KEY_LABELS[_letter] = _letter.upper()
for _digit in "0123456789":
    KEY_LABELS[_digit] = _digit
for _index in range(1, 13):
    KEY_LABELS[f"f{_index}"] = f"F{_index}"
for _index in range(10):
    KEY_LABELS[f"kp{_index}"] = str(_index)
KEY_LABELS.update(
    {
        "-": "-",
        "=": "=",
        "[": "[",
        "]": "]",
        "\\": "\\",
        ";": ";",
        "'": "'",
        ",": ",",
        ".": ".",
        "/": "/",
        "`": "`",
    }
)


def strip_kanata_comment(line: str) -> str:
    return line.split(";;", 1)[0]


def tokenize_row(line: str) -> list[str]:
    line = strip_kanata_comment(line)
    return line.replace("(", " ( ").replace(")", " ) ").split()


def parse_def_rows(path: Path, head: str) -> tuple[str | None, list[list[str]]]:
    lines = path.read_text().splitlines()
    start = None
    name = None
    pattern = re.compile(rf"^\s*\({re.escape(head)}(?:\s+(\S+))?")
    for index, line in enumerate(lines):
        match = pattern.match(line)
        if match:
            start = index + 1
            name = match.group(1)
            break
    if start is None:
        raise SystemExit(f"could not find ({head} ...) in {path}")
    rows: list[list[str]] = []
    for line in lines[start:]:
        if line.strip() == ")":
            break
        tokens = tokenize_row(line)
        if tokens:
            rows.append(tokens)
    return name, rows


def parse_deflayers(path: Path) -> dict[str, list[list[str]]]:
    lines = path.read_text().splitlines()
    layers: dict[str, list[list[str]]] = {}
    index = 0
    pattern = re.compile(r"^\s*\(deflayer\s+(\S+)")
    while index < len(lines):
        match = pattern.match(lines[index])
        if not match:
            index += 1
            continue
        name = match.group(1)
        rows: list[list[str]] = []
        index += 1
        while index < len(lines) and lines[index].strip() != ")":
            tokens = tokenize_row(lines[index])
            if tokens:
                rows.append(tokens)
            index += 1
        layers[name] = rows
        index += 1
    return layers


SEXPR_RE = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+')


def parse_sexprs(text: str):
    text = re.sub(r";;[^\n]*", "", text)
    tokens = SEXPR_RE.findall(text)
    position = 0

    def parse():
        nonlocal position
        token = tokens[position]
        position += 1
        if token == "(":
            values = []
            while position < len(tokens) and tokens[position] != ")":
                values.append(parse())
            position += 1
            return values
        if token.startswith('"') and token.endswith('"'):
            return token[1:-1]
        return token

    forms = []
    while position < len(tokens):
        forms.append(parse())
    return forms


def parse_aliases() -> dict[str, list]:
    aliases: dict[str, list] = {}
    for path in KANATA_ALIASES:
        if not path.exists():
            continue
        for form in parse_sexprs(path.read_text()):
            if not isinstance(form, list) or not form or form[0] != "defalias":
                continue
            values = form[1:]
            for index in range(0, len(values) - 1, 2):
                name = values[index]
                if isinstance(name, str):
                    aliases.setdefault(name, []).append(values[index + 1])
    return aliases


def pretty_key(token: str) -> str:
    if token == "_":
        return "·"
    if token == "XX":
        return "XX"
    if token.startswith("@"):
        return token
    return KEY_LABELS.get(token, token)


def find_form(expr, head: str):
    if isinstance(expr, list):
        if expr and expr[0] == head:
            return expr
        for item in expr:
            found = find_form(item, head)
            if found:
                return found
    return None


def is_number(value) -> bool:
    return isinstance(value, str) and value.isdigit()


def describe_expr(expr, aliases: dict[str, list], depth: int = 0):
    if depth > 8:
        return "…"
    if isinstance(expr, str):
        if expr.startswith("@"):
            name = expr[1:]
            definitions = aliases.get(name)
            if not definitions:
                return "@" + name
            labels = []
            for definition in definitions:
                label = describe_expr(definition, aliases, depth + 1)
                if label not in labels:
                    labels.append(label)
            return " / ".join(labels)
        return pretty_key(expr)
    if not isinstance(expr, list) or not expr:
        return ""
    head = expr[0]
    if not isinstance(head, str):
        return " ".join(str(item) for item in expr)

    if head.startswith("tap-hold"):
        layer = find_form(expr, "layer-toggle")
        rest = [item for item in expr[1:] if not is_number(item)]
        if layer and len(layer) > 1:
            tap = describe_expr(rest[0], aliases, depth + 1) if rest else ""
            return f"tap {tap} / hold {layer[1]}"
        tap = describe_expr(rest[0], aliases, depth + 1) if rest else ""
        hold = describe_expr(rest[-1], aliases, depth + 1) if len(rest) > 1 else ""
        return f"tap {tap} / hold {hold}".strip()

    if head == "caps-word":
        return "caps word"

    if head == "chord":
        arguments = [item for item in expr[1:] if not is_number(item)]
        key = describe_expr(arguments[-1], aliases, depth + 1) if arguments else ""
        return f"chord {key}".strip()

    if head == "tap-dance-eager":
        actions = expr[2] if len(expr) > 2 else []
        if isinstance(actions, list):
            labels = []
            for action in actions:
                label = describe_expr(action, aliases, depth + 1)
                if label and label not in labels:
                    labels.append(label)
            return "tap dance: " + ", ".join(labels)
        return "tap dance"

    if head == "layer-toggle":
        return f"layer {expr[1]}" if len(expr) > 1 else "layer"
    if head == "layer-switch":
        return f"switch {expr[1]}" if len(expr) > 1 else "switch"
    if head in ("on-press", "on-release"):
        action = describe_expr(expr[1], aliases, depth + 1) if len(expr) > 1 else ""
        return f"{head} {action}".strip()
    if head == "multi":
        labels = [
            describe_expr(item, aliases, depth + 1)
            for item in expr[1:]
            if not is_number(item)
        ]
        return ", ".join(label for label in labels if label) or "multi"
    if head in ("press-vkey", "release-vkey"):
        return f"{head} {expr[1]}" if len(expr) > 1 else head

    parts = []
    for item in expr[1:]:
        label = describe_expr(item, aliases, depth + 1)
        if label:
            parts.append(label)
    return parts[0] if len(parts) == 1 else " ".join(parts) or head


def tap_hold_alias(layer_token: str, aliases: dict[str, list]):
    if not layer_token.startswith("@"):
        return None
    definitions = aliases.get(layer_token[1:], [])
    if len(definitions) != 1:
        return None
    expr = definitions[0]
    if not isinstance(expr, list) or not expr or not str(expr[0]).startswith("tap-hold"):
        return None
    layer = find_form(expr, "layer-toggle")
    rest = [item for item in expr[1:] if not is_number(item)]
    if not rest:
        return None
    tap = describe_expr(rest[0], aliases)
    if layer and len(layer) > 1:
        hold = layer[1]
    elif len(rest) > 1:
        hold = describe_expr(rest[-1], aliases)
    else:
        hold = ""
    return tap, hold


def tap_dance_alias(layer_token: str, aliases: dict[str, list]):
    if not layer_token.startswith("@"):
        return None
    definitions = aliases.get(layer_token[1:], [])
    if len(definitions) != 1:
        return None
    expr = definitions[0]
    if not isinstance(expr, list) or not expr or expr[0] != "tap-dance-eager":
        return None
    actions = expr[2] if len(expr) > 2 else []
    if not isinstance(actions, list):
        return None
    labels = [
        describe_expr(action, aliases)
        for action in actions
        if not is_number(action)
    ]
    labels = [label for label in labels if label]
    if not labels:
        return None
    return labels[0], labels[1] if len(labels) > 1 else ""


def kanata_layer_items(
    layer_rows: list[list[str]],
    source_rows: list[list[str]],
    aliases: dict[str, list],
    held_tokens: set[str] | None = None,
) -> list:
    actions: dict[str, tuple[str, str]] = {}
    for source_row, layer_row in zip(source_rows, layer_rows):
        for source_token, layer_token in zip(source_row, layer_row):
            actions[source_token] = (source_token, layer_token)

    held_tokens = held_tokens or set()
    items = []
    for position in POSITIONS:
        entry = actions.get(position.name)
        if entry is None:
            items.append("")
            continue
        source_token, layer_token = entry
        legend = pretty_key(source_token)
        if layer_token == "_":
            item = {"t": legend, "type": "held"} if position.name in held_tokens else legend
            items.append(item)
            continue
        if layer_token == "XX":
            items.append("")
            continue

        tap_hold = tap_hold_alias(layer_token, aliases)
        if tap_hold is not None:
            tap, hold = tap_hold
            item = {"t": tap, "type": "modified"}
            if hold:
                item["h"] = hold
            if legend not in (tap, hold):
                item["tl"] = legend
            if position.name in held_tokens:
                item["type"] = "modified held"
            items.append(item)
            continue

        tap_dance = tap_dance_alias(layer_token, aliases)
        if tap_dance is not None:
            tap, hold = tap_dance
            item = {"t": tap, "type": "modified"}
            if hold:
                item["h"] = hold
            if legend not in (tap, hold):
                item["tl"] = legend
            if position.name in held_tokens:
                item["type"] = "modified held"
            items.append(item)
            continue

        action = describe_expr(layer_token, aliases)
        if action.startswith(legend + " / "):
            action = action[len(legend) + 3 :]
        if action == legend:
            items.append(action)
        else:
            key_type = "modified held" if position.name in held_tokens else "modified"
            items.append({"tl": legend, "t": action, "type": key_type})
    return items


def build_awesome_layers(path: Path) -> dict[str, list]:
    groups = group_bindings(parse_awful_bindings(path))
    layers: dict[str, list] = {}
    order = [
        frozenset({"Super"}),
        frozenset({"Super", "Shift"}),
        frozenset({"Super", "Ctrl"}),
        frozenset({"Super", "Ctrl", "Shift"}),
        frozenset({"Alt"}),
        frozenset({"Alt", "Shift"}),
        frozenset({"Shift"}),
        frozenset(),
    ]
    for modifiers in order:
        group = groups.get(modifiers)
        if not group or not has_visible_binding(group):
            continue
        layer = layer_for(group, modifiers)
        if any(layer):
            layers[modifiers_label(modifiers)] = layer
    return layers


def slug(name: str) -> str:
    return name.lower().replace("+", "-").replace(" ", "-")


def keymap_command() -> list[str]:
    custom = os.environ.get("KEYMAP_DRAWER")
    if custom:
        return shlex.split(custom)
    if shutil.which("keymap"):
        return ["keymap"]
    if shutil.which("nix"):
        return ["nix", "run", "nixpkgs#keymap-drawer", "--"]
    raise SystemExit(
        "keymap-drawer not found. Install it or set KEYMAP_DRAWER to the command."
    )


def draw(yaml_path: Path, layout_path: Path, layer: str, output: Path) -> None:
    command = [
        *keymap_command(),
        "draw",
        str(yaml_path),
        "-j",
        str(layout_path),
        "-s",
        layer,
        "-o",
        str(output),
    ]
    subprocess.run(command, check=True)


def readme_section(
    kanata_layers: dict[str, list], awesome_layers: dict[str, list]
) -> str:
    lines = [
        "## Keymaps",
        "",
        "These diagrams are generated with "
        "[keymap-drawer](https://github.com/caksoylar/keymap-drawer) from the live "
        "kanata and awesomewm configs. Regenerate them after changing either config:",
        "",
        "```sh",
        "bin/generate-keymaps.py",
        "```",
        "",
        "All diagrams use a 60% ANSI layout. Bindings on keys outside that layout "
        "(numpad, arrows, media, Print, and mouse buttons) are omitted. The disabled "
        "kanata layer is not illustrated. Remapped and bound keys are highlighted, "
        "and the keys held to activate a layer (left modifiers for awesomewm, `;` "
        "for kanata vimnav) are highlighted in red.",
        "",
        "### Kanata",
        "",
        "The kanata config is split across `kanata.kbd`, `internal_alias.kbd`, and "
        "`external_alias.kbd`. Aliased keys show the resolved action; where the "
        "internal and external alias files differ, both are listed.",
        "",
    ]
    for layer in KANATA_LAYERS:
        if layer not in kanata_layers:
            continue
        lines += [
            f"#### {layer}",
            "",
            LAYER_NOTES.get(layer, ""),
            "",
            f"![kanata {layer} layer](docs/keymaps/kanata-{slug(layer)}.svg)",
            "",
        ]

    lines += [
        "### AwesomeWM",
        "",
        "`Mod4` is mapped to `Super`. Keys are grouped by modifier set.",
        "",
    ]
    for layer in awesome_layers:
        lines += [
            f"#### {layer}",
            "",
            f"![awesomewm {layer} bindings](docs/keymaps/awesome-{slug(layer)}.svg)",
            "",
        ]
    return "\n".join(lines)


def update_readme(section: str) -> None:
    text = README.read_text()
    block = f"{README_START}\n{section.rstrip()}\n{README_END}\n"
    if README_START in text and README_END in text:
        start = text.index(README_START)
        end = text.index(README_END) + len(README_END)
        text = text[:start] + block.rstrip("\n") + text[end:]
    else:
        marker = "\n# Import Chain"
        index = text.find(marker)
        if index != -1:
            text = text[:index] + "\n" + block + text[index:]
        else:
            text = text.rstrip() + "\n\n" + block
    README.write_text(text)


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    _, source_rows = parse_def_rows(KANATA_SRC, "defsrc")
    kanata_sources = parse_deflayers(KANATA_SRC)
    aliases = parse_aliases()

    kanata_layers: dict[str, list] = {}
    for layer in KANATA_LAYERS:
        if layer not in kanata_sources:
            continue
        held_tokens = {";"} if layer == "vimnav" else set()
        kanata_layers[layer] = kanata_layer_items(
            kanata_sources[layer], source_rows, aliases, held_tokens
        )

    awesome_layers = build_awesome_layers(AWESOME_RC)

    layout_path = OUT_DIR / "keymap-layout.json"
    layout_path.write_text(json.dumps(dump_layout(), indent=2) + "\n")
    try:
        layout_ref = layout_path.relative_to(ROOT).as_posix()
    except ValueError:
        layout_ref = layout_path.as_posix()

    kanata_yaml = OUT_DIR / "kanata.keymap.yaml"
    kanata_yaml.write_text(dump_keymap(kanata_layers, layout_ref))
    awesome_yaml = OUT_DIR / "awesome.keymap.yaml"
    awesome_yaml.write_text(dump_keymap(awesome_layers, layout_ref))

    expected: set[str] = set()
    for layer in kanata_layers:
        output = OUT_DIR / f"kanata-{slug(layer)}.svg"
        draw(kanata_yaml, layout_path, layer, output)
        expected.add(output.name)
    for layer in awesome_layers:
        output = OUT_DIR / f"awesome-{slug(layer)}.svg"
        draw(awesome_yaml, layout_path, layer, output)
        expected.add(output.name)

    for path in OUT_DIR.glob("*.svg"):
        if path.name not in expected:
            path.unlink()
    stale = OUT_DIR / "awesome-layout.json"
    if stale.exists():
        stale.unlink()

    update_readme(readme_section(kanata_layers, awesome_layers))

    for name in sorted(expected):
        print(f"wrote docs/keymaps/{name}")
    print("updated README.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
