#!/usr/bin/env python3
"""Name AwesomeWM workspaces with a local LLM.

This is intentionally a simple, experimental CLI tool. By default it asks
AwesomeWM for the tags (workspaces) on every screen and sends their window
titles to an OpenAI-compatible server. With --screenshots it also switches to
each non-empty tag and includes a screenshot of that screen. Names are cached
by window titles and invocation settings. If every non-empty workspace already
has a non-numeric name, the script exits without changing anything. Use
--force to bypass both checks. The original selected tags are restored at the
end when screenshots were captured.
"""

import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_BASE_URL = os.environ.get("OPENAI_API_BASE", "http://titanic-tail:11433/v1")
DEFAULT_MODEL = os.environ.get("WORKSPACE_RENAME_MODEL", "qwen2.5-vl-3b")

SYSTEM_PROMPT = (
    "You name desktop workspaces. Use the window titles and, when a "
    "screenshot is provided, the screenshot. Reply with a short workspace "
    "name of one to three words (at most {max_length} characters). Use Title "
    "Case. Do not use quotes, trailing punctuation, or explanations. Reply "
    "with the name only."
)

BATCH_SYSTEM_PROMPT = (
    "You name desktop workspaces. Use the window titles and, when a "
    "screenshot is provided, the screenshot. For each numbered workspace, "
    "reply with a short workspace name of one to three words (at most "
    "{max_length} characters). Use Title Case. Do not use quotes, trailing "
    "punctuation, or explanations. Reply with exactly one line per workspace "
    "in the format \"N. Name\" and nothing else."
)

LIST_WORKSPACES_LUA = r"""
local function hex(s)
    return (s:gsub(".", function(c)
        return string.format("%02x", string.byte(c))
    end))
end
local out = {}
for si = 1, screen.count() do
    local s = screen[si]
    local g = s.geometry
    for ti = 1, #s.tags do
        local t = s.tags[ti]
        local clients = {}
        for _, c in ipairs(t:clients()) do
            clients[#clients + 1] = c.name or c.class or ""
        end
        local record = table.concat({
            si,
            ti,
            t.name,
            tostring(t.selected),
            g.x,
            g.y,
            g.width,
            g.height,
            table.concat(clients, "\31"),
        }, "\30")
        out[#out + 1] = hex(record)
    end
end
return table.concat(out, ",")
"""


@dataclass
class Workspace:
    screen: int
    tag: int
    name: str
    selected: bool
    x: int
    y: int
    width: int
    height: int
    clients: list[str] = field(default_factory=list)


CACHE_VERSION = 1
DEFAULT_CACHE_FILE = (
    Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    / "workspace_rename"
    / "cache.json"
)


class CommandError(RuntimeError):
    pass


def is_usable_name(value):
    return bool(value) and any(character.isalnum() for character in value)


def has_custom_name(workspace):
    name = workspace.name.strip()
    return is_usable_name(name) and not name.isdigit()


def cache_key(workspace, args):
    payload = {
        "version": CACHE_VERSION,
        "titles": sorted(workspace.clients),
        "model": args.model,
        "max_length": args.max_length,
        "screenshots": args.screenshots,
        "base_url": args.base_url.rstrip("/"),
    }
    encoded = json.dumps(payload, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def load_cache(path):
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        return {}
    except (OSError, json.JSONDecodeError) as error:
        print(f"warning: ignoring cache {path}: {error}", file=sys.stderr)
        return {}

    if not isinstance(data, dict) or data.get("version") != CACHE_VERSION:
        return {}
    entries = data.get("entries")
    return entries if isinstance(entries, dict) else {}


def save_cache(path, entries):
    data = {"version": CACHE_VERSION, "entries": entries}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + ".tmp")
        temporary.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
        temporary.replace(path)
    except OSError as error:
        print(f"warning: could not write cache {path}: {error}", file=sys.stderr)


def run_command(args, *, input_text=None):
    try:
        result = subprocess.run(
            args,
            input=input_text,
            text=True,
            capture_output=True,
            check=False,
        )
    except FileNotFoundError as error:
        raise CommandError(f"required command not found: {args[0]}") from error

    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise CommandError(f"{args[0]} failed: {detail or 'unknown error'}")
    return result.stdout


def awesome_client(lua):
    output = run_command(["awesome-client"], input_text=lua)
    match = re.search(r'string "(.*)"', output, re.DOTALL)
    if match:
        return match.group(1)
    return ""


def awesome_exec(lua):
    run_command(["awesome-client"], input_text=lua)


def lua_string(value):
    escaped = (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )
    return f'"{escaped}"'


def list_workspaces():
    payload = awesome_client(LIST_WORKSPACES_LUA)
    workspaces = []
    for record_hex in payload.split(","):
        if not record_hex:
            continue
        try:
            record = bytes.fromhex(record_hex).decode("utf-8", "replace")
        except ValueError:
            continue
        fields = record.split("\x1e")
        if len(fields) != 9:
            continue
        (
            screen,
            tag,
            name,
            selected,
            x,
            y,
            width,
            height,
            clients,
        ) = fields
        workspaces.append(
            Workspace(
                screen=int(screen),
                tag=int(tag),
                name=name,
                selected=selected == "true",
                x=int(x),
                y=int(y),
                width=int(width),
                height=int(height),
                clients=[c for c in clients.split("\x1f") if c],
            )
        )
    return workspaces


def view_workspace(workspace):
    awesome_exec(
        f"local s = screen[{workspace.screen}]; "
        f"local t = s and s.tags[{workspace.tag}]; "
        "if t then t:view_only() end"
    )


def rename_workspace(workspace, name):
    awesome_exec(
        f"local s = screen[{workspace.screen}]; "
        f"local t = s and s.tags[{workspace.tag}]; "
        f"if t then t.name = {lua_string(name)} end"
    )


def restore_workspaces(workspaces):
    for workspace in workspaces:
        if workspace.selected:
            view_workspace(workspace)


def find_command(*names):
    for name in names:
        path = shutil.which(name)
        if path:
            return path
    return None


def capture_screenshot(workspace, destination, max_width):
    import_cmd = find_command("import")
    magick_cmd = find_command("magick", "convert")
    if not import_cmd:
        raise CommandError("ImageMagick 'import' command not found")
    if not magick_cmd:
        raise CommandError("ImageMagick 'magick' or 'convert' command not found")

    raw = destination.with_suffix(".png")
    crop = f"{workspace.width}x{workspace.height}+{workspace.x}+{workspace.y}"
    run_command(
        [
            import_cmd,
            "-window",
            "root",
            "-crop",
            crop,
            "+repage",
            str(raw),
        ]
    )

    try:
        run_command(
            [
                magick_cmd,
                str(raw),
                "-resize",
                f"{max_width}x{max_width}>",
                "-strip",
                "-quality",
                "82",
                str(destination),
            ]
        )
    finally:
        raw.unlink(missing_ok=True)


def clean_name(value, max_length):
    value = value.strip()
    if not value:
        return ""
    value = value.splitlines()[0].strip()
    value = value.strip("`'\" ")
    value = re.sub(r"workspace", "", value, flags=re.IGNORECASE)
    value = re.sub(r"^(tag|name)\s*[:=-]\s*", "", value, flags=re.IGNORECASE)
    value = re.sub(r"[\x00-\x1f\x7f]", "", value)
    value = re.sub(r"\s+", " ", value).strip(" .,;:!?-")
    value = value.strip("/\\|")
    if len(value) > max_length:
        shortened = value[:max_length].rsplit(" ", 1)[0]
        value = shortened or value[:max_length]
    if not is_usable_name(value):
        return ""
    return value


def request_chat(payload, args):
    api_key = args.api_key or os.environ.get("OPENAI_API_KEY", "")
    request = urllib.request.Request(
        args.base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    if api_key:
        request.add_header("Authorization", f"Bearer {api_key}")

    try:
        with urllib.request.urlopen(request, timeout=args.timeout) as response:
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")
        raise CommandError(f"LLM request failed ({error.code}): {detail}") from error
    except urllib.error.URLError as error:
        raise CommandError(f"LLM request failed: {error.reason}") from error

    data = json.loads(body)
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as error:
        raise CommandError(f"unexpected LLM response: {body}") from error

    if isinstance(content, list):
        content = " ".join(
            part.get("text", "")
            for part in content
            if isinstance(part, dict) and part.get("type") == "text"
        )
    return content or ""


def titles_text(workspace):
    titles = "\n".join(f"- {title}" for title in workspace.clients)
    return titles or "(no window titles)"


def image_content(image_path):
    image = base64.b64encode(image_path.read_bytes()).decode("ascii")
    return {
        "type": "image_url",
        "image_url": {
            "url": f"data:image/jpeg;base64,{image}",
        },
    }


def ask_llm(workspace, image_path, args):
    user_content = [
        {
            "type": "text",
            "text": (
                f"Window titles:\n{titles_text(workspace)}\n\n"
                "Suggest a short 1-3 word name for these windows."
            ),
        }
    ]
    if image_path is not None:
        user_content.append(image_content(image_path))

    for attempt in range(2):
        payload = {
            "model": args.model,
            "messages": [
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT.format(max_length=args.max_length),
                },
                {
                    "role": "user",
                    "content": user_content,
                },
            ],
            "temperature": args.temperature if attempt == 0 else 0.0,
            "max_tokens": 32,
        }
        name = clean_name(request_chat(payload, args), args.max_length)
        if name:
            return name

    return ""


def parse_batch_names(content, count, max_length):
    names = [""] * count
    for line in content.splitlines():
        match = re.match(r"\s*(\d+)\s*[.)\]:-]\s*(.+)", line)
        if not match:
            continue
        index = int(match.group(1)) - 1
        if 0 <= index < count and not names[index]:
            names[index] = clean_name(match.group(2), max_length)

    if not any(names):
        lines = [line.strip() for line in content.splitlines() if line.strip()]
        if len(lines) == count:
            names = [clean_name(line, max_length) for line in lines]

    return names


def ask_llm_batch(workspaces, image_paths, args):
    content = [
        {
            "type": "text",
            "text": (
                "Name each numbered group of windows. Reply with one line per "
                "group in the same order, formatted as \"N. Name\"."
            ),
        }
    ]
    for index, workspace in enumerate(workspaces, 1):
        content.append(
            {
                "type": "text",
                "text": (
                    f"{index}. screen {workspace.screen}, "
                    f"workspace {workspace.tag}\n{titles_text(workspace)}"
                ),
            }
        )
        image_path = image_paths.get((workspace.screen, workspace.tag))
        if image_path is not None:
            content.append(image_content(image_path))

    max_tokens = max(64, 32 * len(workspaces))
    names = [""] * len(workspaces)
    for attempt in range(2):
        payload = {
            "model": args.model,
            "messages": [
                {
                    "role": "system",
                    "content": BATCH_SYSTEM_PROMPT.format(
                        max_length=args.max_length
                    ),
                },
                {
                    "role": "user",
                    "content": content,
                },
            ],
            "temperature": args.temperature if attempt == 0 else 0.0,
            "max_tokens": max_tokens,
        }
        names = parse_batch_names(
            request_chat(payload, args), len(workspaces), args.max_length
        )
        if all(names):
            break

    return names


def run_batch(targets, selected, args):
    cache = load_cache(args.cache_file)
    cache_dirty = False

    screenshot_dir = None
    cleanup_dir = False
    if args.screenshots:
        if args.screenshot_dir:
            screenshot_dir = args.screenshot_dir
            screenshot_dir.mkdir(parents=True, exist_ok=True)
        else:
            screenshot_dir = Path(tempfile.mkdtemp(prefix="workspace-rename-"))
            cleanup_dir = not args.keep_screenshots

    failures = 0
    try:
        image_paths = {}
        if args.screenshots:
            assert screenshot_dir is not None
            for workspace in targets:
                label = f"screen {workspace.screen}, workspace {workspace.tag}"
                print(f"Capturing {label} ({workspace.name})...", flush=True)
                try:
                    view_workspace(workspace)
                    time.sleep(args.delay)
                    image_path = screenshot_dir / (
                        f"screen{workspace.screen}-tag{workspace.tag}.jpg"
                    )
                    capture_screenshot(workspace, image_path, args.max_width)
                    image_paths[(workspace.screen, workspace.tag)] = image_path
                except (CommandError, OSError) as error:
                    failures += 1
                    print(f"  failed: {error}", file=sys.stderr)

        action = "Capturing" if args.screenshots else "Naming"
        print(
            f"{action} {len(targets)} workspaces in one request...",
            flush=True,
        )
        try:
            names = ask_llm_batch(targets, image_paths, args)
        except (CommandError, OSError, ValueError, json.JSONDecodeError) as error:
            failures += 1
            print(f"  failed: {error}", file=sys.stderr)
            names = [""] * len(targets)

        for workspace, name in zip(targets, names):
            label = f"screen {workspace.screen}, workspace {workspace.tag}"
            if not name:
                failures += 1
                print(
                    f"  failed: model returned an empty or invalid name for "
                    f"{label}",
                    file=sys.stderr,
                )
                continue

            print(f"  {label}: {workspace.name!r} -> {name!r}")
            cache[cache_key(workspace, args)] = {
                "name": name,
                "titles": sorted(workspace.clients),
            }
            cache_dirty = True

            if not args.dry_run and workspace.name != name:
                try:
                    rename_workspace(workspace, name)
                except CommandError as error:
                    failures += 1
                    print(f"  rename failed: {error}", file=sys.stderr)
    finally:
        if cache_dirty:
            save_cache(args.cache_file, cache)

        if args.screenshots and not args.no_restore:
            try:
                restore_workspaces(selected)
            except CommandError as error:
                failures += 1
                print(f"warning: could not restore workspaces: {error}", file=sys.stderr)

        if cleanup_dir and screenshot_dir:
            shutil.rmtree(screenshot_dir, ignore_errors=True)
        elif args.screenshots and args.keep_screenshots and not args.screenshot_dir:
            print(f"Screenshots kept in {screenshot_dir}")

    return 1 if failures else 0


def parse_args():
    parser = argparse.ArgumentParser(
        description=(
            "Ask a local LLM for short AwesomeWM workspace names using window "
            "titles. Pass --screenshots to also include a screenshot of each "
            "workspace."
        )
    )
    parser.add_argument(
        "--base-url",
        default=DEFAULT_BASE_URL,
        help=f"OpenAI-compatible API base URL (default: {DEFAULT_BASE_URL})",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help=(
            f"model name (default: {DEFAULT_MODEL}); must be vision-capable "
            "when using --screenshots"
        ),
    )
    parser.add_argument(
        "--api-key",
        default=os.environ.get("OPENAI_API_KEY", ""),
        help="API key, if the server requires one (default: $OPENAI_API_KEY)",
    )
    parser.add_argument(
        "--max-length",
        type=int,
        default=24,
        help="maximum workspace name length in characters (default: 24)",
    )
    parser.add_argument(
        "--max-width",
        type=int,
        default=1280,
        help="resize screenshots to this width before sending (default: 1280)",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.5,
        help="seconds to wait after switching workspaces (default: 0.5)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=120.0,
        help="LLM request timeout in seconds (default: 120)",
    )
    parser.add_argument(
        "--temperature",
        type=float,
        default=0.2,
        help="LLM sampling temperature (default: 0.2)",
    )
    parser.add_argument(
        "--screenshots",
        action="store_true",
        help="also send a screenshot of each workspace to the model",
    )
    parser.add_argument(
        "--screenshot-dir",
        type=Path,
        help="directory for screenshots (default: a temporary directory)",
    )
    parser.add_argument(
        "--keep-screenshots",
        action="store_true",
        help="keep screenshots when no --screenshot-dir was given",
    )
    parser.add_argument(
        "--include-empty",
        action="store_true",
        help="also name empty workspaces",
    )
    parser.add_argument(
        "--batch",
        action="store_true",
        help="name all workspaces in a single LLM request",
    )
    parser.add_argument(
        "--cache-file",
        type=Path,
        default=DEFAULT_CACHE_FILE,
        help=f"cache file (default: {DEFAULT_CACHE_FILE})",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help=(
            "ignore cached names and the already-named check, and ask the "
            "model again"
        ),
    )
    parser.add_argument(
        "--reset-names",
        action="store_true",
        help="reset every workspace name to a number instead of asking the LLM",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print names without renaming workspaces",
    )
    parser.add_argument(
        "--no-restore",
        action="store_true",
        help="leave the last workspace visible instead of restoring the original",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    args.max_length = max(1, args.max_length)

    try:
        workspaces = list_workspaces()
    except CommandError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    if not workspaces:
        print("error: no AwesomeWM workspaces found", file=sys.stderr)
        return 1

    if args.reset_names:
        failures = 0
        for workspace in workspaces:
            label = f"screen {workspace.screen}, workspace {workspace.tag}"
            name = str(workspace.tag)
            if workspace.name == name:
                continue
            print(f"Resetting {label} ({workspace.name}) -> {name!r}")
            if not args.dry_run:
                try:
                    rename_workspace(workspace, name)
                except CommandError as error:
                    failures += 1
                    print(f"  rename failed: {error}", file=sys.stderr)
        return 1 if failures else 0

    selected = [workspace for workspace in workspaces if workspace.selected]
    targets = [
        workspace
        for workspace in workspaces
        if args.include_empty or workspace.clients
    ]
    if not targets:
        print("No non-empty workspaces to name.")
        return 0

    non_empty = [workspace for workspace in workspaces if workspace.clients]
    if (
        not args.force
        and non_empty
        and all(has_custom_name(workspace) for workspace in non_empty)
    ):
        print("All non-empty workspaces already have names; use --force to update.")
        return 0

    if args.batch:
        return run_batch(targets, selected, args)

    cache = load_cache(args.cache_file)
    cache_dirty = False

    screenshot_dir = None
    cleanup_dir = False
    if args.screenshots:
        if args.screenshot_dir:
            screenshot_dir = args.screenshot_dir
            screenshot_dir.mkdir(parents=True, exist_ok=True)
        else:
            screenshot_dir = Path(tempfile.mkdtemp(prefix="workspace-rename-"))
            cleanup_dir = not args.keep_screenshots

    failures = 0
    try:
        for workspace in targets:
            label = f"screen {workspace.screen}, workspace {workspace.tag}"
            key = cache_key(workspace, args)
            name = None
            if not args.force:
                entry = cache.get(key)
                if isinstance(entry, dict):
                    cached_name = entry.get("name")
                    if isinstance(cached_name, str) and is_usable_name(cached_name):
                        name = cached_name

            if name is not None:
                print(
                    f"Using cached name for {label} "
                    f"({workspace.name}): {name!r}"
                )
            else:
                action = "Capturing" if args.screenshots else "Naming"
                print(f"{action} {label} ({workspace.name})...", flush=True)
                image_path = None
                try:
                    if args.screenshots:
                        assert screenshot_dir is not None
                        view_workspace(workspace)
                        time.sleep(args.delay)
                        image_path = screenshot_dir / (
                            f"screen{workspace.screen}-tag{workspace.tag}.jpg"
                        )
                        capture_screenshot(workspace, image_path, args.max_width)
                    name = ask_llm(workspace, image_path, args)
                except (CommandError, OSError, ValueError, json.JSONDecodeError) as error:
                    failures += 1
                    print(f"  failed: {error}", file=sys.stderr)
                    continue

                if not name:
                    failures += 1
                    print(
                        "  failed: model returned an empty or invalid name",
                        file=sys.stderr,
                    )
                    continue

                print(f"  {workspace.name!r} -> {name!r}")
                cache[key] = {
                    "name": name,
                    "titles": sorted(workspace.clients),
                }
                cache_dirty = True

            if not args.dry_run and workspace.name != name:
                try:
                    rename_workspace(workspace, name)
                except CommandError as error:
                    failures += 1
                    print(f"  rename failed: {error}", file=sys.stderr)
    finally:
        if cache_dirty:
            save_cache(args.cache_file, cache)

        if args.screenshots and not args.no_restore:
            try:
                restore_workspaces(selected)
            except CommandError as error:
                failures += 1
                print(f"warning: could not restore workspaces: {error}", file=sys.stderr)

        if cleanup_dir and screenshot_dir:
            shutil.rmtree(screenshot_dir, ignore_errors=True)
        elif args.screenshots and args.keep_screenshots and not args.screenshot_dir:
            print(f"Screenshots kept in {screenshot_dir}")

    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
