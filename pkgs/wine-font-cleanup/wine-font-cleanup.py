#!/usr/bin/env python3
"""Remove stale font paths from Wine/Proton registry files.

Wine caches host fonts as absolute Z:\\ paths in the prefix registry. On
NixOS those paths can live in /nix/store; after a rebuild and garbage
collection they no longer exist. Wine then resolves each missing path with
a case-insensitive lookup that scans the whole parent directory, which is
extremely slow for /nix/store. Delete entries whose files are gone so Wine
never tries to look them up.
"""

import os
import re
import sys
import tempfile
from pathlib import Path

SEP = chr(92) * 2
Z_PREFIX = "Z:" + SEP

# Paths that only exist inside the Steam Runtime container, not on the host.
CONTAINER_PREFIXES = (
    "/run/",
    "/usr/",
    "/etc/",
    "/lib/",
    "/lib64/",
    "/bin/",
    "/sbin/",
)

FONT_SECTION_LEAVES = {"Fonts", "External Fonts"}


def steam_roots():
    home = Path.home()
    candidates = [home / ".local/share/Steam", home / ".steam/steam"]
    roots = []
    seen = set()

    def add(path):
        try:
            resolved = Path(path).resolve()
        except OSError:
            return
        if resolved.is_dir() and resolved not in seen:
            seen.add(resolved)
            roots.append(resolved)

    for base in candidates:
        if not base.is_dir():
            continue
        add(base)
        vdf = base / "steamapps/libraryfolders.vdf"
        try:
            text = vdf.read_text(errors="replace")
        except OSError:
            continue
        for match in re.finditer(r'"path"\s+"([^"]+)"', text):
            add(match.group(1))
    return roots


def wineserver_running():
    uid = os.getuid()
    try:
        pids = os.listdir("/proc")
    except OSError:
        return False
    for pid in pids:
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/comm", encoding="utf-8", errors="replace") as f:
                if f.read().strip() != "wineserver":
                    continue
            if os.stat(f"/proc/{pid}").st_uid == uid:
                return True
        except OSError:
            continue
    return False


def cleanup_registry(path):
    try:
        with open(path, "r", errors="surrogateescape") as f:
            lines = f.readlines()
    except OSError:
        return 0

    out = []
    section = None
    removed = 0

    for line in lines:
        if line.startswith("["):
            match = re.match(r"^\[(.*?)\]", line)
            section = match.group(1) if match else None

        if (
            section
            and section.split(SEP)[-1] in FONT_SECTION_LEAVES
            and line.startswith('"')
        ):
            parts = line.split('"')
            if len(parts) >= 4 and parts[2] == "=" and parts[3].startswith(Z_PREFIX):
                value = parts[3]
                host_path = value[2:].replace(SEP, "/")
                if not host_path.startswith(CONTAINER_PREFIXES) and not os.path.exists(
                    host_path
                ):
                    removed += 1
                    continue

        out.append(line)

    if removed == 0:
        return 0

    stat = os.stat(path)
    fd, tmp = tempfile.mkstemp(
        prefix=".wine-font-cleanup-", dir=os.path.dirname(path)
    )
    try:
        with os.fdopen(fd, "w", errors="surrogateescape") as f:
            f.writelines(out)
        os.chmod(tmp, stat.st_mode)
        try:
            os.chown(tmp, stat.st_uid, stat.st_gid)
        except OSError:
            pass
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise

    return removed


def main():
    if wineserver_running():
        return 0

    total = 0
    for root in steam_roots():
        compatdata = root / "steamapps/compatdata"
        if not compatdata.is_dir():
            continue
        for reg in sorted(compatdata.glob("*/pfx/*.reg")):
            if reg.name not in ("system.reg", "user.reg") or not reg.is_file():
                continue
            total += cleanup_registry(reg)

    if total and os.environ.get("WINE_FONT_CLEANUP_VERBOSE"):
        print(f"wine-font-cleanup: removed {total} stale font entries", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
