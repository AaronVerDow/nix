#!/usr/bin/env python3
"""Rank icon themes in nixpkgs by how many of this configuration's icons they provide.

The default icon list is taken from this repository:

  * the awesome battery widget in common/dotfiles/dot_config/awesome/rc.lua
  * desktop entries in hosts/games/home.nix, pkgs/my_camset, and pkgs/huestacean

Examples:
    bin/icon-theme-coverage.py
    bin/icon-theme-coverage.py --icons camera video-display battery-full-symbolic
    bin/icon-theme-coverage.py --top 10 --missing
    bin/icon-theme-coverage.py --only papirus --json
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path

BATTERY_ICONS = [
    "battery-empty-symbolic",
    "battery-empty-charging-symbolic",
    "battery-caution-symbolic",
    "battery-caution-charging-symbolic",
    "battery-low-symbolic",
    "battery-low-charging-symbolic",
    "battery-good-symbolic",
    "battery-good-charging-symbolic",
    "battery-full-symbolic",
    "battery-full-charging-symbolic",
]

DESKTOP_ICONS = [
    "camera",
    "video-display",
]

BUNDLED_ICONS = [
    "huestacean",
    "numworks",
    "remarkable",
]

THEMEABLE_ICONS = BATTERY_ICONS + DESKTOP_ICONS
DEFAULT_ICONS = THEMEABLE_ICONS + BUNDLED_ICONS

SEARCH_TERMS = ("icon theme", "icon-theme", "icon pack", "icons")
ICON_SUFFIXES = (".svg", ".svgz", ".png", ".xpm")
SKIP_NAMESPACES = {
    "gnomeExtensions",
    "vscode-extensions",
    "haskellPackages",
    "luaPackages",
    "lua51Packages",
    "lua52Packages",
    "lua53Packages",
    "lua54Packages",
    "lua55Packages",
    "luajitPackages",
    "nodePackages",
    "ocamlPackages",
    "ocamlPackages_latest",
    "python313Packages",
    "python314Packages",
    "qt6Packages",
    "texlivePackages",
    "typstPackages",
    "vimPlugins",
}


@dataclass
class Theme:
    name: str
    package: str
    path: str
    icons: set[str] = field(default_factory=set)


@dataclass
class Package:
    attr: str
    pname: str
    themes: list[Theme] = field(default_factory=list)
    error: str | None = None


def run(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(cmd, text=True, capture_output=True)
    if check and proc.returncode != 0:
        detail = proc.stderr.strip() or proc.stdout.strip()
        raise SystemExit(f"command failed: {' '.join(cmd)}\n{detail}")
    return proc


def current_system() -> str:
    proc = run(["nix", "eval", "--raw", "--impure", "--expr", "builtins.currentSystem"], check=False)
    if proc.returncode == 0 and proc.stdout.strip():
        return proc.stdout.strip()
    return "x86_64-linux"


def short_attr(attr: str) -> str:
    return re.sub(r"^legacyPackages\.[^.]+\.", "", attr)


def looks_like_icon_theme(attr: str, info: dict) -> bool:
    short = short_attr(attr)
    parts = short.split(".")
    if any(part in SKIP_NAMESPACES for part in parts):
        return False

    pname = str(info.get("pname") or parts[-1]).lower()
    desc = str(info.get("description") or "").lower()
    text = f"{pname} {desc}"

    if "icon" not in text:
        return False
    if any(word in pname for word in ("folder", "slicer", "extract", "preview", "browser", "font", "library")):
        return False
    if "extension" in desc:
        return False

    return (
        "icon theme" in desc
        or "icon pack" in desc
        or re.search(r"(^|[-_])(icon|icons)([-_]|$)", pname) is not None
    )


def discover_candidates(ref: str, terms: tuple[str, ...]) -> dict[str, dict]:
    candidates: dict[str, dict] = {}
    for term in terms:
        proc = run(["nix", "search", ref, term, "--json"], check=False)
        if proc.returncode != 0:
            print(f"warning: nix search {term!r} failed: {proc.stderr.strip()}", file=sys.stderr)
            continue
        try:
            found = json.loads(proc.stdout)
        except json.JSONDecodeError:
            print(f"warning: could not parse nix search output for {term!r}", file=sys.stderr)
            continue
        for attr, info in found.items():
            if not attr.startswith("legacyPackages."):
                continue
            if looks_like_icon_theme(attr, info):
                candidates[short_attr(attr)] = info
    return candidates


def icon_name(path: Path) -> str | None:
    name = path.name.lower()
    for suffix in ICON_SUFFIXES:
        if name.endswith(suffix):
            name = name[: -len(suffix)]
            break
    else:
        return None
    if name.endswith(".symbolic"):
        name = name[: -len(".symbolic")]
    return name


def scan_theme(theme_dir: Path, package: str) -> Theme | None:
    index = theme_dir / "index.theme"
    if not index.is_file():
        return None

    icons: set[str] = set()
    for root, dirs, files in os.walk(theme_dir, followlinks=True):
        dirs[:] = [d for d in dirs if d not in ("cursors",)]
        for filename in files:
            name = icon_name(Path(filename))
            if name:
                icons.add(name)

    if not icons:
        return None
    return Theme(name=theme_dir.name, package=package, path=str(theme_dir), icons=icons)


def cache_file(cache_dir: Path, out_path: str) -> Path:
    digest = hashlib.sha256(out_path.encode()).hexdigest()[:24]
    return cache_dir / f"{digest}.json.gz"


def load_cached(cache_dir: Path, out_path: str) -> list[Theme] | None:
    path = cache_file(cache_dir, out_path)
    if not path.is_file():
        return None
    try:
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            raw = json.load(handle)
        return [
            Theme(name=item["name"], package=item["package"], path=item["path"], icons=set(item["icons"]))
            for item in raw
        ]
    except (OSError, ValueError, KeyError):
        return None


def store_cached(cache_dir: Path, out_path: str, themes: list[Theme]) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    raw = [
        {"name": theme.name, "package": theme.package, "path": theme.path, "icons": sorted(theme.icons)}
        for theme in themes
    ]
    with gzip.open(cache_file(cache_dir, out_path), "wt", encoding="utf-8") as handle:
        json.dump(raw, handle)


def inspect_package(ref: str, attr: str, cache_dir: Path, refresh: bool, allow_unfree: bool) -> Package:
    cmd = ["nix", "build"]
    if allow_unfree:
        cmd.append("--impure")
    cmd.extend(["--no-link", "--print-out-paths", f"{ref}#{attr}"])
    proc = run(cmd, check=False)
    if proc.returncode != 0:
        lines = [line.strip() for line in proc.stderr.splitlines() if line.strip()]
        error = next(
            (line for line in lines if line.startswith("error:") and line.strip() != "error:"),
            lines[-1] if lines else "build failed",
        )
        return Package(attr=attr, pname=attr, error=error)

    themes: list[Theme] = []
    for out_path in proc.stdout.split():
        cached = None if refresh else load_cached(cache_dir, out_path)
        if cached is not None:
            themes.extend(cached)
            continue

        package_themes: list[Theme] = []
        icons_root = Path(out_path) / "share" / "icons"
        if icons_root.is_dir():
            for theme_dir in sorted(icons_root.iterdir()):
                if not theme_dir.is_dir():
                    continue
                theme = scan_theme(theme_dir, attr)
                if theme is not None:
                    package_themes.append(theme)
        if package_themes:
            store_cached(cache_dir, out_path, package_themes)
        themes.extend(package_themes)

    return Package(attr=attr, pname=attr, themes=themes)


def matches_only(package: Package, patterns: list[str]) -> bool:
    haystack = package.attr.lower()
    return any(pattern.lower() in haystack for pattern in patterns)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Rank nixpkgs icon themes by coverage of this configuration's icons.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "The default icons come from the awesome battery widget and desktop entries in this repo.\n"
            "Use --all to include app icons bundled by local packages, which no system theme provides."
        ),
    )
    parser.add_argument("icons", nargs="*", help="icon names to check instead of the defaults")
    parser.add_argument("--icons-file", type=Path, help="file with one icon name per line")
    parser.add_argument("--all", action="store_true", help="include bundled app icons in the default set")
    parser.add_argument("--nixpkgs", default="nixpkgs", help="flake ref to search (default: nixpkgs)")
    parser.add_argument("--search-term", action="append", dest="search_terms", help="nix search term; may be repeated")
    parser.add_argument("--only", action="append", default=[], metavar="PATTERN", help="only inspect matching package attributes")
    parser.add_argument("--jobs", type=int, default=min(4, os.cpu_count() or 1), help="parallel nix builds")
    parser.add_argument("--top", type=int, default=20, help="number of results to print; 0 means all")
    parser.add_argument("--by-theme", action="store_true", help="rank individual theme variants instead of packages")
    parser.add_argument("--missing", action="store_true", help="print missing icons for each theme")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    parser.add_argument("--list-candidates", action="store_true", help="list candidate packages and exit")
    parser.add_argument("--refresh", action="store_true", help="ignore the icon index cache")
    parser.add_argument("--no-unfree", action="store_true", help="do not allow unfree packages (allowed by default)")
    parser.add_argument("--cache-dir", type=Path, help="cache directory (default: $XDG_CACHE_HOME/icon-theme-coverage)")
    args = parser.parse_args()

    icons: list[str] = []
    if args.icons:
        icons.extend(args.icons)
    if args.icons_file:
        icons.extend(
            line.strip()
            for line in args.icons_file.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        )
    if not icons:
        icons = list(DEFAULT_ICONS if args.all else THEMEABLE_ICONS)

    icons = list(dict.fromkeys(icons))
    icon_set = set(icons)
    terms = tuple(args.search_terms or SEARCH_TERMS)

    system = current_system()
    candidates = discover_candidates(args.nixpkgs, terms)
    if args.only:
        candidates = {
            attr: info
            for attr, info in candidates.items()
            if any(pattern.lower() in attr.lower() for pattern in args.only)
        }

    if args.list_candidates:
        for attr in sorted(candidates):
            print(attr)
        return 0

    if not candidates:
        print("no candidate icon theme packages found", file=sys.stderr)
        return 1

    cache_dir = args.cache_dir or Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "icon-theme-coverage"
    allow_unfree = not args.no_unfree
    if allow_unfree:
        os.environ["NIXPKGS_ALLOW_UNFREE"] = "1"

    packages: list[Package] = []
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        futures = {
            pool.submit(inspect_package, args.nixpkgs, attr, cache_dir, args.refresh, allow_unfree): attr
            for attr in candidates
        }
        for future in as_completed(futures):
            package = future.result()
            packages.append(package)
            if package.error:
                print(f"warning: skipped {package.attr}: {package.error}", file=sys.stderr)

    themes: dict[str, Theme] = {}
    for package in packages:
        for theme in package.themes:
            themes.setdefault(theme.path, theme)

    results = []
    for theme in themes.values():
        covered = sorted(icon_set & theme.icons)
        missing = sorted(icon_set - theme.icons)
        results.append(
            {
                "theme": theme.name,
                "package": theme.package,
                "path": theme.path,
                "covered": len(covered),
                "total": len(icons),
                "theme_icons": len(theme.icons),
                "missing": missing,
            }
        )

    if args.by_theme:
        results.sort(key=lambda item: (-item["covered"], -item["theme_icons"], item["theme"].lower(), item["package"]))
    else:
        grouped: dict[str, dict] = {}
        for item in results:
            package = grouped.get(item["package"])
            if package is None:
                grouped[item["package"]] = dict(item, variants=1)
                continue
            package["variants"] += 1
            if (item["covered"], item["theme_icons"]) > (package["covered"], package["theme_icons"]):
                variants = package["variants"]
                grouped[item["package"]] = dict(item, variants=variants)
        results = list(grouped.values())
        results.sort(key=lambda item: (-item["covered"], -item["theme_icons"], item["package"].lower()))

    shown = results if args.top == 0 else results[: args.top]

    if args.json:
        json.dump(
            {
                "system": system,
                "nixpkgs": args.nixpkgs,
                "icons": icons,
                "results": shown,
            },
            sys.stdout,
            indent=2,
        )
        sys.stdout.write("\n")
        return 0

    print(f"system:  {system}")
    print(f"nixpkgs: {args.nixpkgs}")
    print(f"icons:   {len(icons)}")
    print(f"themes:  {len(results)}")
    print()

    if args.by_theme:
        headers = ["Theme", "Package", "Coverage", "Icons"]
        rows = [
            (item["theme"], item["package"], f"{item['covered']}/{item['total']}", str(item["theme_icons"]), item)
            for item in shown
        ]
    else:
        headers = ["Package", "Best theme", "Coverage", "Icons", "Variants"]
        rows = [
            (item["package"], item["theme"], f"{item['covered']}/{item['total']}", str(item["theme_icons"]), str(item["variants"]), item)
            for item in shown
        ]
    if args.missing:
        headers.append("Missing")

    left_aligned = {"Theme", "Package", "Best theme", "Missing"}
    widths = [len(header) for header in headers]
    for row in rows:
        for index, value in enumerate(row[:-1]):
            widths[index] = max(widths[index], len(value))

    def render(values: list[str]) -> str:
        cells = []
        for index, value in enumerate(values):
            if headers[index] in left_aligned:
                cells.append(f"{value:<{widths[index]}}")
            else:
                cells.append(f"{value:>{widths[index]}}")
        return "  ".join(cells)

    print(render(headers))
    print("  ".join("-" * widths[index] for index in range(len(headers))))
    for row in rows:
        item = row[-1]
        values = list(row[:-1])
        if args.missing:
            values.append(", ".join(item["missing"]) if item["missing"] else "-")
        print(render(values))

    if not shown:
        print("no icon themes found")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130)
