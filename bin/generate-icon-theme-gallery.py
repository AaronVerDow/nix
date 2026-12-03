#!/usr/bin/env python3
"""Generate an HTML gallery of nixpkgs icon themes with sample icons.

The gallery lists every candidate icon-theme package found by
bin/icon-theme-coverage.py and shows, for each package's best variant, samples of:

  * folder icons
  * system-tray icons used by this setup
  * the apps most frequently launched through rofi

Icons are embedded as data URIs so the generated HTML is self-contained.

Examples:
    bin/generate-icon-theme-gallery.py
    bin/generate-icon-theme-gallery.py --rofi-count 20 --output docs/icon-themes.html
    bin/generate-icon-theme-gallery.py --only papirus --output /tmp/papirus.html
"""

from __future__ import annotations

import argparse
import base64
import gzip
import html
import importlib.util
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

COVERAGE_SCRIPT = Path(__file__).with_name("icon-theme-coverage.py")
spec = importlib.util.spec_from_file_location("icon_theme_coverage", COVERAGE_SCRIPT)
if spec is None or spec.loader is None:
    raise SystemExit(f"could not load {COVERAGE_SCRIPT}")
itc = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = itc
spec.loader.exec_module(itc)

FOLDER_SAMPLES = [
    ("folder", "Folder", ("folder", "folder-symbolic")),
    ("folder-home", "Home", ("folder-home", "user-home", "folder_home")),
    ("folder-download", "Downloads", ("folder-download", "folder-downloads", "folder-download-open")),
    ("folder-documents", "Documents", ("folder-documents", "folder-document")),
    ("folder-pictures", "Pictures", ("folder-pictures", "folder-image", "folder-images")),
]

TRAY_SAMPLES = [
    ("battery-full-symbolic", "Battery full", ("battery-full-symbolic", "battery-100-symbolic", "battery-full")),
    (
        "battery-caution-charging-symbolic",
        "Battery charging",
        ("battery-caution-charging-symbolic", "battery-020-charging-symbolic", "battery-charging-symbolic"),
    ),
    ("audio-volume-high-symbolic", "Volume high", ("audio-volume-high-symbolic", "audio-volume-high")),
    ("audio-volume-muted-symbolic", "Volume muted", ("audio-volume-muted-symbolic", "audio-volume-muted")),
    (
        "network-wireless-signal-excellent-symbolic",
        "Wi-Fi",
        (
            "network-wireless-signal-excellent-symbolic",
            "network-wireless-signal-excellent",
            "network-wireless-symbolic",
            "nm-signal-100",
        ),
    ),
    ("bluetooth-active-symbolic", "Bluetooth", ("bluetooth-active-symbolic", "bluetooth-active", "bluetooth")),
]

APP_ALIASES = {
    "numworks": ("numworks", "epsilon", "accessories-calculator", "accessories-calculator-symbolic"),
    "steam_icon_2379780": ("steam_icon_2379780", "steam", "applications-games"),
    "cursor": ("cursor", "code", "text-editor", "accessories-text-editor"),
    "pcmanfm": ("pcmanfm", "pcmanfm-qt", "system-file-manager"),
    "org.xfce.screenshooter": ("org.xfce.screenshooter", "xfce4-screenshooter", "applets-screenshooter"),
    "display": ("display", "arandr", "video-display", "preferences-desktop-display"),
    "barrier": ("barrier", "input-leap", "preferences-system-network"),
    "chromium-nix": ("chromium", "chromium-browser", "chromium-browser-symbolic"),
    "idea-ultimate": ("idea-ultimate", "idea", "jetbrains-idea"),
    "tor-browser": ("tor-browser", "torbrowser", "torbrowser-launcher"),
    "spotify-client": ("spotify-client", "spotify"),
    "thunar": ("org.xfce.thunar", "thunar", "system-file-manager"),
    "pcmanfm-qt": ("pcmanfm-qt", "system-file-manager"),
    "remarkable": ("remarkable", "accessories-text-editor"),
    "via-nativia": ("via-nativia", "via", "keyboard"),
    "com.github.maoschanz.drawing": ("com.github.maoschanz.drawing", "drawing"),
    "org.inkscape.Inkscape": ("org.inkscape.Inkscape", "inkscape"),
    "org.gnome.Evince": ("org.gnome.Evince", "evince", "x-office-document"),
    "blueman": ("blueman", "bluetooth", "bluetooth-active"),
    "com.saivert.pwvucontrol": ("com.saivert.pwvucontrol", "pwvucontrol", "multimedia-volume-control"),
    "org.xfce.thunar": ("org.xfce.thunar", "thunar", "system-file-manager"),
    "onlyoffice-desktopeditors": ("onlyoffice-desktopeditors", "org.onlyoffice.desktopeditors"),
    "org.onlyoffice.desktopeditors": ("org.onlyoffice.desktopeditors", "onlyoffice-desktopeditors"),
    "avatar-default": ("avatar-default", "avatar-default-symbolic", "user-info", "user-info-symbolic"),
}

REMOVED_APPS = {
    "epsilon",
    "epsilon.desktop",
    "numworks",
    "cursor",
    "cursor.desktop",
    "arandr",
    "arandr.desktop",
    "display",
    "pcmanfm",
    "pcmanfm.desktop",
    "com.github.maoschanz.drawing",
    "com.github.maoschanz.drawing.desktop",
    "nixrd_com.github.maoschanz.drawing",
    "drawing",
    "xfce4-screenshooter",
    "xfce4-screenshooter.desktop",
    "org.xfce.screenshooter",
    "screenshot",
}

EXTRA_APPS = [
    ("steam", "Steam", ("steam",)),
    ("org.xfce.thunar", "Thunar", ("org.xfce.thunar", "thunar", "system-file-manager")),
    ("onlyoffice-desktopeditors", "ONLYOFFICE", ("onlyoffice-desktopeditors", "org.onlyoffice.desktopeditors")),
]

LOGIN_SAMPLES = [
    (
        "avatar-default",
        "Login avatar",
        ("avatar-default", "avatar-default-symbolic", "user-info", "user-info-symbolic"),
    ),
]

PLACEHOLDER = (
    "data:image/svg+xml;base64,"
    + base64.b64encode(
        b'<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" viewBox="0 0 32 32">'
        b'<rect x="1" y="1" width="30" height="30" rx="5" fill="none" stroke="#666" stroke-dasharray="3 3"/>'
        b'<path d="M10 10l12 12M22 10L10 22" stroke="#666" stroke-width="2"/>'
        b"</svg>"
    ).decode("ascii")
)


@dataclass(frozen=True)
class Sample:
    key: str
    label: str
    names: tuple[str, ...]


@dataclass
class App:
    count: int
    desktop_id: str
    name: str
    icon: str
    icon_names: tuple[str, ...]


def suffix_rank(path: Path) -> int:
    name = path.name.lower()
    for index, suffix in enumerate((".svg", ".svgz", ".png", ".xpm")):
        if name.endswith(suffix):
            return 4 - index
    return 0


def dimension_rank(path: Path) -> int:
    text = str(path)
    if "scalable" in text:
        return 9999
    match = re.search(r"(\d+)x\d+", text)
    return int(match.group(1)) if match else 0


def icon_file_map(theme_path: str) -> dict[str, Path]:
    best: dict[str, tuple[tuple[int, int, int], Path]] = {}
    for root, dirs, files in os.walk(theme_path, followlinks=True):
        dirs[:] = [directory for directory in dirs if directory != "cursors"]
        for filename in files:
            path = Path(root) / filename
            name = itc.icon_name(path)
            if not name:
                continue
            try:
                resolved = path.resolve()
                if not resolved.exists():
                    continue
            except OSError:
                continue
            score = (suffix_rank(path), dimension_rank(path), len(str(path)))
            previous = best.get(name)
            if previous is None or score > previous[0]:
                best[name] = (score, path)
    return {name: item[1] for name, item in best.items()}


def data_uri(path: Path, cache: dict[str, str]) -> str:
    key = str(path)
    if key in cache:
        return cache[key]

    suffix = path.suffix.lower()
    if suffix == ".svgz":
        payload = gzip.decompress(path.read_bytes())
        mime = "image/svg+xml"
    elif suffix in (".svg",):
        payload = path.read_bytes()
        mime = "image/svg+xml"
    elif suffix in (".png",):
        payload = path.read_bytes()
        mime = "image/png"
    elif suffix in (".xpm",):
        payload = path.read_bytes()
        mime = "image/x-xpixmap"
    else:
        payload = path.read_bytes()
        mime = "application/octet-stream"

    uri = f"data:{mime};base64,{base64.b64encode(payload).decode('ascii')}"
    cache[key] = uri
    return uri


def resolve_icon(names: tuple[str, ...], files: dict[str, Path]) -> tuple[Path | None, str | None]:
    for name in names:
        path = files.get(name.lower())
        if path is not None:
            return path, name
    return None, None


def xdg_application_dirs() -> list[Path]:
    directories = [
        Path(item) / "applications"
        for item in os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":")
        if item
    ]
    directories.extend(
        [
            Path.home() / ".local/share/applications",
            Path.home() / ".local/share/flatpak/exports/share/applications",
            Path("/var/lib/flatpak/exports/share/applications"),
        ]
    )
    return [directory for directory in directories if directory.is_dir()]


def desktop_index() -> dict[str, Path]:
    index: dict[str, Path] = {}
    for directory in xdg_application_dirs():
        try:
            for path in directory.glob("*.desktop"):
                index.setdefault(path.name.lower(), path)
        except OSError:
            continue
    return index


def desktop_fields(path: Path | None) -> dict[str, str]:
    if path is None:
        return {}
    fields: dict[str, str] = {}
    try:
        lines = path.read_text(errors="replace").splitlines()
    except OSError:
        return fields
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("["):
            if line.startswith("[") and fields:
                break
            continue
        if "=" in line:
            key, value = line.split("=", 1)
            fields.setdefault(key, value)
    return fields


def load_rofi_apps(cache_path: Path, desktop_files: dict[str, Path], limit: int | None) -> list[App]:
    if not cache_path.is_file():
        return []
    entries: list[tuple[int, str]] = []
    for line in cache_path.read_text(errors="replace").splitlines():
        match = re.match(r"\s*(\d+)\s+(.+?)\s*$", line)
        if match:
            entries.append((int(match.group(1)), match.group(2)))
    entries.sort(key=lambda item: (-item[0], item[1].lower()))

    apps: list[App] = []
    selected = entries if limit is None or limit <= 0 else entries[:limit]
    for count, desktop_id in selected:
        path = desktop_files.get(desktop_id.lower())
        fields = desktop_fields(path)
        icon = fields.get("Icon", "").strip()
        if not icon:
            stem = desktop_id[:-8] if desktop_id.lower().endswith(".desktop") else desktop_id
            if stem.startswith("nixrd_"):
                stem = stem[len("nixrd_") :]
            icon = stem
        name = fields.get("Name", Path(desktop_id).stem)
        base = Path(icon).name if icon.startswith("/") else icon
        if base.lower().endswith((".png", ".svg", ".xpm")):
            base = base.rsplit(".", 1)[0]
        names = [base]
        names.extend(APP_ALIASES.get(base, ()))
        if icon.startswith("/"):
            names.insert(1, icon)
        names.extend(
            [
                desktop_id[:-8] if desktop_id.lower().endswith(".desktop") else desktop_id,
                desktop_id.replace(".desktop", ""),
            ]
        )
        deduped = tuple(dict.fromkeys(name.lower() for name in names if name))
        apps.append(App(count=count, desktop_id=desktop_id, name=name, icon=base, icon_names=deduped))
    return apps


def is_removed_app(app: App) -> bool:
    keys = {app.desktop_id.lower(), app.icon.lower(), app.name.lower()}
    if app.desktop_id.lower().endswith(".desktop"):
        keys.add(app.desktop_id.lower()[:-8])
    return bool(keys & REMOVED_APPS)


def select_apps(all_apps: list[App], count: int) -> list[App]:
    selected = [app for app in all_apps[:count] if not is_removed_app(app)]
    by_icon = {app.icon.lower(): app for app in all_apps}
    for icon, name, aliases in EXTRA_APPS:
        existing = by_icon.get(icon.lower())
        if existing is None:
            existing = App(count=0, desktop_id=f"{icon}.desktop", name=name, icon=icon, icon_names=())
        names = tuple(dict.fromkeys([icon, *aliases, *existing.icon_names]))
        app = App(
            count=existing.count,
            desktop_id=existing.desktop_id or f"{icon}.desktop",
            name=name,
            icon=icon,
            icon_names=names,
        )
        if not any(item.icon.lower() == icon.lower() for item in selected):
            selected.append(app)
    return selected


def render_figure(sample: Sample, files: dict[str, Path], uri_cache: dict[str, str]) -> str:
    path, used = resolve_icon(sample.names, files)
    alias = used is not None and used.lower() != sample.names[0].lower()
    if path is None:
        src = PLACEHOLDER
        title = f"{sample.label}: no matching icon"
        classes = "sample missing"
    else:
        src = data_uri(path, uri_cache)
        title = f"{sample.label}: {used}"
        classes = "sample alias" if alias else "sample"

    return (
        f'<figure class="{classes}" title="{html.escape(title)}">'
        f'<img loading="lazy" src="{src}" alt="{html.escape(sample.label)}">'
        f"<figcaption>{html.escape(sample.label)}</figcaption>"
        f"</figure>"
    )


def render_group(title: str, samples: list[Sample], files: dict[str, Path], uri_cache: dict[str, str]) -> str:
    figures = "".join(render_figure(sample, files, uri_cache) for sample in samples)
    return f'<div class="group"><h4>{html.escape(title)}</h4><div class="samples">{figures}</div></div>'


def anchor(package: str) -> str:
    return "pkg-" + re.sub(r"[^a-zA-Z0-9_-]+", "-", package)


def build_document(
    packages: list[itc.Package],
    skipped: list[itc.Package],
    apps: list[App],
    icon_names: list[str],
    current_theme: str,
    nixpkgs: str,
    system: str,
    all_variants: bool,
) -> str:
    icon_set = set(icon_names)
    rows: list[tuple[itc.Package, itc.Theme, int, int]] = []
    for package in packages:
        if not package.themes:
            continue
        if all_variants:
            themes = sorted(package.themes, key=lambda theme: theme.name.lower())
        else:
            themes = [
                max(
                    package.themes,
                    key=lambda theme: (
                        len(icon_set & theme.icons),
                        len(theme.icons),
                        theme.name.lower().endswith("-dark"),
                    ),
                )
            ]
        for theme in themes:
            rows.append((package, theme, len(icon_set & theme.icons), len(theme.icons)))
    rows.sort(key=lambda item: (-item[2], -item[3], item[0].attr.lower(), item[1].name.lower()))

    app_samples = [Sample(app.icon, app.name, app.icon_names) for app in apps]
    login_samples = [Sample(key, label, names) for key, label, names in LOGIN_SAMPLES]
    all_sample_labels = (
        [label for _, label, _ in FOLDER_SAMPLES]
        + [label for _, label, _ in TRAY_SAMPLES]
        + [app.name for app in apps]
        + [sample.label for sample in login_samples]
    )

    summary_rows = []
    cards = []
    uri_cache: dict[str, str] = {}

    for rank, (package, theme, covered, icon_count) in enumerate(rows, start=1):
        files = icon_file_map(theme.path)
        card_id = anchor(f"{package.attr}-{theme.name}")
        if all_variants:
            summary_rows.append(
                "<tr>"
                f'<td class="num">{rank}</td>'
                f'<td><a href="#{card_id}">{html.escape(package.attr)}</a></td>'
                f"<td>{html.escape(theme.name)}</td>"
                f'<td class="num">{covered}/{len(icon_names)}</td>'
                f'<td class="num">{icon_count}</td>'
                "</tr>"
            )
        else:
            summary_rows.append(
                "<tr>"
                f'<td class="num">{rank}</td>'
                f'<td><a href="#{card_id}">{html.escape(package.attr)}</a></td>'
                f"<td>{html.escape(theme.name)}</td>"
                f'<td class="num">{covered}/{len(icon_names)}</td>'
                f'<td class="num">{icon_count}</td>'
                f'<td class="num">{len(package.themes)}</td>'
                "</tr>"
            )

        current = " current" if package.attr == "papirus-icon-theme" and theme.name == "Papirus-Dark" else ""
        variants = "".join(f"<li>{html.escape(item.name)}</li>" for item in sorted(package.themes, key=lambda entry: entry.name.lower()))
        if all_variants:
            title = theme.name
            subtitle = f'Package: <code>{html.escape(package.attr)}</code>'
            variant_badge = ""
            details = ""
        else:
            title = package.attr
            subtitle = f"Best variant: <strong>{html.escape(theme.name)}</strong>"
            variant_badge = f"<span>{len(package.themes)} variants</span>"
            details = f"<details><summary>All variants ({len(package.themes)})</summary><ul>{variants}</ul></details>"
        cards.append(
            f'<section class="theme{current}" id="{card_id}">'
            "<header>"
            f'<h3>{html.escape(title)}</h3>'
            '<div class="badges">'
            f'<span>{covered}/{len(icon_names)} setup icons</span>'
            f"<span>{icon_count} theme icons</span>"
            f"{variant_badge}"
            "</div>"
            f'<p class="best">{subtitle}</p>'
            "</header>"
            '<div class="groups">'
            + render_group("Folders", [Sample(key, label, names) for key, label, names in FOLDER_SAMPLES], files, uri_cache)
            + render_group("System tray", [Sample(key, label, names) for key, label, names in TRAY_SAMPLES], files, uri_cache)
            + render_group("Top rofi apps", app_samples, files, uri_cache)
            + render_group("Login page", login_samples, files, uri_cache)
            + "</div>"
            f"{details}"
            "</section>"
        )

    skipped_rows = "".join(
        f"<li><strong>{html.escape(package.attr)}</strong>: {html.escape(package.error or 'unknown error')}</li>"
        for package in skipped
    )

    app_rows = []
    for app in apps:
        launches = str(app.count) if app.count else "&mdash;"
        app_rows.append(
            "<tr>"
            f'<td class="num">{launches}</td>'
            f"<td>{html.escape(app.name)}</td>"
            f"<td><code>{html.escape(app.desktop_id)}</code></td>"
            f"<td><code>{html.escape(app.icon)}</code></td>"
            "</tr>"
        )

    generated = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z")
    sample_note = ", ".join(all_sample_labels)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{"Icon theme variants" if all_variants else "Icon theme candidates"}</title>
<style>
:root {{
  color-scheme: dark;
  --bg: #1d1f21;
  --panel: #26292c;
  --panel-2: #2d3135;
  --text: #eceff4;
  --muted: #a3abb3;
  --accent: #8fbcbb;
  --accent-2: #a3be8c;
  --border: #3b4045;
}}
* {{ box-sizing: border-box; }}
body {{
  margin: 0;
  padding: 2rem;
  background: var(--bg);
  color: var(--text);
  font: 15px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif;
}}
h1, h2, h3, h4 {{ line-height: 1.2; }}
h1 {{ margin: 0 0 .35rem; font-size: 2rem; }}
h2 {{ margin-top: 2.5rem; border-bottom: 1px solid var(--border); padding-bottom: .4rem; }}
h3 {{ margin: 0 0 .5rem; font-size: 1.1rem; overflow-wrap: anywhere; }}
h4 {{ margin: 0 0 .6rem; font-size: .78rem; text-transform: uppercase; letter-spacing: .08em; color: var(--muted); }}
a {{ color: var(--accent); text-decoration: none; }}
a:hover {{ text-decoration: underline; }}
code {{ color: #e5c07b; overflow-wrap: anywhere; }}
.meta {{ color: var(--muted); }}
.lead {{ max-width: 80ch; color: var(--muted); }}
.legend {{ display: flex; gap: 1rem; flex-wrap: wrap; margin: 1rem 0; color: var(--muted); font-size: .9rem; }}
.legend span::before {{ content: ""; display: inline-block; width: .8rem; height: .8rem; margin-right: .4rem; border-radius: 2px; vertical-align: -.1rem; }}
.legend .direct::before {{ background: var(--accent); }}
.legend .alias::before {{ background: var(--accent-2); }}
.legend .missing::before {{ border: 1px dashed #666; }}
table {{ width: 100%; border-collapse: collapse; margin-top: 1rem; }}
th, td {{ text-align: left; padding: .45rem .6rem; border-bottom: 1px solid var(--border); vertical-align: top; }}
th {{ color: var(--muted); font-size: .8rem; text-transform: uppercase; letter-spacing: .06em; }}
td.num, th.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
tbody tr:hover {{ background: var(--panel); }}
.theme {{ background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 1rem; margin: 1rem 0; }}
.theme.current {{ border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent) inset; }}
.theme header {{ margin-bottom: .75rem; }}
.badges {{ display: flex; gap: .4rem; flex-wrap: wrap; margin-bottom: .5rem; }}
.badges span {{ background: var(--panel-2); border: 1px solid var(--border); border-radius: 999px; padding: .1rem .55rem; font-size: .8rem; color: var(--muted); }}
.best {{ margin: 0; color: var(--muted); }}
.best strong {{ color: var(--text); }}
.groups {{ display: grid; gap: 1rem; }}
@media (min-width: 1100px) {{ .groups {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} }}
.group {{ background: var(--panel-2); border-radius: 8px; padding: .75rem; }}
.samples {{ display: flex; flex-wrap: wrap; gap: .35rem; }}
.sample {{ width: 4.25rem; margin: 0; text-align: center; }}
.sample img {{ width: 32px; height: 32px; object-fit: contain; display: block; margin: 0 auto .2rem; }}
.sample figcaption {{ font-size: .62rem; color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
.sample.alias img {{ outline: 1px dashed var(--accent-2); outline-offset: 2px; border-radius: 4px; }}
.sample.missing img {{ opacity: .55; }}
details {{ margin-top: .75rem; color: var(--muted); }}
details ul {{ columns: 3 12rem; font-size: .85rem; }}
.note {{ background: var(--panel); border-left: 3px solid var(--accent); padding: .75rem 1rem; border-radius: 4px; color: var(--muted); }}
</style>
</head>
<body>
<h1>{"Icon theme variants" if all_variants else "Icon theme candidates"}</h1>
<p class="meta">Generated {html.escape(generated)} &middot; {html.escape(system)} &middot; {html.escape(nixpkgs)} &middot; current theme: {html.escape(current_theme)}</p>
<p class="lead">Every candidate icon-theme package found in nixpkgs, ranked by coverage of the {len(icon_names)} icons this setup references. Each card shows samples from {('each variant' if all_variants else "the package's best variant")}. Dotted icons are aliases used when the exact icon is missing; an X means no matching icon was found.</p>
<div class="legend">
  <span class="direct">direct icon</span>
  <span class="alias">alias / similar icon</span>
  <span class="missing">missing icon</span>
</div>
<p class="note">Sample slots: {html.escape(sample_note)}. The app list comes from rofi's drun usage cache, so it reflects the apps most frequently launched with rofi on this machine.</p>

<h2>Rofi top apps</h2>
<table>
<thead><tr><th class="num">Launches</th><th>App</th><th>Desktop entry</th><th>Icon name</th></tr></thead>
<tbody>{''.join(app_rows)}</tbody>
</table>

<h2>{"All variants" if all_variants else "All candidates"}</h2>
<table>
<thead><tr><th class="num">Rank</th><th>Package</th><th>{'Variant' if all_variants else 'Best variant'}</th><th class="num">Coverage</th><th class="num">Theme icons</th>{'' if all_variants else '<th class="num">Variants</th>'}</tr></thead>
<tbody>{''.join(summary_rows)}</tbody>
</table>

<h2>Gallery</h2>
{''.join(cards)}

<h2>Skipped candidates</h2>
{('<ul>' + skipped_rows + '</ul>') if skipped_rows else '<p class="meta">None.</p>'}
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate an HTML gallery of nixpkgs icon themes with sample icons.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--output", type=Path, default=Path("docs/icon-themes.html"), help="output HTML file")
    parser.add_argument("--nixpkgs", default="nixpkgs", help="flake ref to search (default: nixpkgs)")
    parser.add_argument("--jobs", type=int, default=min(4, os.cpu_count() or 1), help="parallel nix builds")
    parser.add_argument("--only", action="append", default=[], metavar="PATTERN", help="only include matching packages")
    parser.add_argument("--rofi-cache", type=Path, default=Path.home() / ".cache/rofi3.druncache", help="rofi drun cache")
    parser.add_argument("--rofi-count", type=int, default=12, help="number of top rofi apps to include")
    parser.add_argument("--all-variants", action="store_true", help="show every theme variant instead of one best variant per package")
    parser.add_argument("--cache-dir", type=Path, help="icon index cache directory")
    parser.add_argument("--refresh", action="store_true", help="ignore the icon index cache")
    args = parser.parse_args()

    from concurrent.futures import ThreadPoolExecutor, as_completed

    os.environ["NIXPKGS_ALLOW_UNFREE"] = "1"
    system = itc.current_system()
    candidates = itc.discover_candidates(args.nixpkgs, itc.SEARCH_TERMS)
    if args.only:
        candidates = {
            attr: info
            for attr, info in candidates.items()
            if any(pattern.lower() in attr.lower() for pattern in args.only)
        }
    if not candidates:
        print("no candidate icon theme packages found", file=sys.stderr)
        return 1

    cache_dir = args.cache_dir or Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "icon-theme-coverage"
    packages: list[itc.Package] = []
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        futures = {
            pool.submit(itc.inspect_package, args.nixpkgs, attr, cache_dir, args.refresh, True): attr
            for attr in candidates
        }
        for future in as_completed(futures):
            package = future.result()
            packages.append(package)
            if package.error:
                print(f"warning: skipped {package.attr}: {package.error}", file=sys.stderr)

    skipped = sorted((package for package in packages if package.error), key=lambda item: item.attr.lower())
    built = [package for package in packages if package.themes]

    desktop_files = desktop_index()
    all_apps = load_rofi_apps(args.rofi_cache, desktop_files, None)
    apps = select_apps(all_apps, args.rofi_count)

    output = build_document(
        packages=built,
        skipped=skipped,
        apps=apps,
        icon_names=list(itc.THEMEABLE_ICONS),
        current_theme="Papirus-Dark",
        nixpkgs=args.nixpkgs,
        system=system,
        all_variants=args.all_variants,
    )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(output, encoding="utf-8")
    if args.all_variants:
        count = sum(len(package.themes) for package in built)
        kind = "variants"
    else:
        count = len(built)
        kind = "packages"
    print(f"wrote {args.output} ({count} {kind}, {len(skipped)} skipped, {len(apps)} app samples)")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130)
