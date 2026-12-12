#!/usr/bin/env python3
"""Minimal PipeWire mixer: one output device, a master fader and per-app faders."""

import os
import signal
import sys
import time

_RESIDENT = "--resident" in sys.argv
_signal_pipe = None
if _RESIDENT:
    _sig_read, _sig_write = os.pipe()
    os.set_blocking(_sig_read, False)
    os.set_blocking(_sig_write, False)
    _signal_pipe = (_sig_read, _sig_write)

    def _queue_signal(token):
        try:
            os.write(_sig_write, token)
        except OSError:
            pass

    signal.signal(signal.SIGUSR1, lambda *_: _queue_signal(b"1"))
    signal.signal(signal.SIGUSR2, lambda *_: _queue_signal(b"2"))

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
gi.require_version("Pango", "1.0")

from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango  # noqa: E402
import pulsectl  # noqa: E402

APP_ID = "com.averdow.VolumeMixer"
POLL_MS = 1000
COOLDOWN = 1.5  # seconds to ignore remote values after the user moves a control

MUTE_ON = "audio-volume-muted-symbolic"
MUTE_OFF = "audio-volume-high-symbolic"
MASTER_ICON = "audio-volume-high-symbolic"
FALLBACK_ICON = "application-x-executable"

CSS = """
scale.fader trough {
  min-width: 8px;
  border-radius: 4px;
}
scale.fader slider {
  min-width: 28px;
  min-height: 18px;
  border-radius: 4px;
}
"""


def truthy(value):
    try:
        return bool(int(value))
    except (TypeError, ValueError):
        return bool(value)


def _normalize_key(value):
    return "".join(ch for ch in value.lower() if ch.isalnum())


class IconResolver:
    """Map a playback stream to the best matching application icon."""

    def __init__(self):
        self._loaded = False
        self._by_key = {}

    def _load(self):
        if self._loaded:
            return
        self._loaded = True
        try:
            apps = Gio.AppInfo.get_all()
        except Exception:
            return
        for app in apps:
            try:
                if not app.should_show():
                    continue
                icon = app.get_icon()
            except Exception:
                continue
            if icon is None:
                continue
            app_id = app.get_id()
            self._add(app_id, icon)
            if app_id and app_id.endswith(".desktop"):
                self._add(app_id[: -len(".desktop")], icon)
            executable = app.get_executable()
            if executable:
                self._add(os.path.basename(executable), icon)
            self._add(app.get_name(), icon)
            self._add(app.get_display_name(), icon)

    def _add(self, key, icon):
        if key:
            self._by_key.setdefault(_normalize_key(key), icon)

    def _lookup(self, key):
        if not key:
            return None
        self._load()
        return self._by_key.get(_normalize_key(key))

    def resolve(self, si):
        props = si.proplist
        display = Gdk.Display.get_default()
        theme = Gtk.IconTheme.get_for_display(display) if display is not None else None

        icon_name = props.get("application.icon_name")
        if icon_name and theme is not None and theme.has_icon(icon_name):
            return ("name", icon_name)

        binary = props.get("application.process.binary") or ""
        for candidate in (
            icon_name,
            os.path.basename(binary),
            props.get("application.name"),
            props.get("media.name"),
        ):
            icon = self._lookup(candidate)
            if icon is not None:
                return ("gicon", icon)

        for fallback in (FALLBACK_ICON, "application-x-executable-symbolic", "audio-x-generic"):
            if theme is None or theme.has_icon(fallback):
                return ("name", fallback)
        return ("name", FALLBACK_ICON)


class MixerWindow(Adw.ApplicationWindow):
    def __init__(self, app, pulse):
        super().__init__(application=app, title="Volume Mixer")
        self.pulse = pulse
        self.updating = False
        self.last_user = {}
        self.sink_names = []
        self.sink_labels = []
        self.app_rows = {}
        self.icons = IconResolver()

        self.set_default_size(760, 560)

        self._install_css()
        self._build_ui()
        self._refresh()
        GLib.timeout_add(POLL_MS, self._tick)

    # ----- UI construction -------------------------------------------------

    def _install_css(self):
        display = Gdk.Display.get_default()
        if display is None:
            return
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS.encode())
        Gtk.StyleContext.add_provider_for_display(
            display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

    def _build_ui(self):
        header = Adw.HeaderBar()
        self.device_drop = Gtk.DropDown(model=Gtk.StringList.new(["Loading..."]))
        self.device_drop.set_valign(Gtk.Align.CENTER)
        self.device_drop.set_size_request(280, -1)
        self.device_drop.set_tooltip_text("Output device")
        self.device_drop.connect("notify::selected", self._on_device_selected)
        header.set_title_widget(self.device_drop)

        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(header)
        self.set_content(toolbar)

        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        for side in ("start", "end", "top", "bottom"):
            getattr(body, f"set_margin_{side}")(12)

        self.apps_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.apps_box.set_valign(Gtk.Align.FILL)

        self.placeholder = Gtk.Label(label="No applications playing audio")
        self.placeholder.add_css_class("dim-label")
        self.placeholder.set_hexpand(True)
        self.placeholder.set_vexpand(True)
        self.placeholder.set_halign(Gtk.Align.CENTER)
        self.placeholder.set_valign(Gtk.Align.CENTER)
        self.apps_box.append(self.placeholder)

        self.master = self._make_strip(MASTER_ICON)
        self.master["name"].set_text("Master")
        self.master["name"].add_css_class("heading")
        self.master["scale"].connect("value-changed", self._on_master_volume_changed)
        self.master["mute"].connect("toggled", self._on_master_mute_toggled)
        body.append(self.master["card"])

        body.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        scroller.set_hexpand(True)
        scroller.set_vexpand(True)
        scroller.set_child(self.apps_box)
        body.append(scroller)

        toolbar.set_content(body)

    def _make_strip(self, icon=None):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        card.add_css_class("card")
        card.set_size_request(112, -1)

        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        for side in ("start", "end", "top", "bottom"):
            getattr(inner, f"set_margin_{side}")(10)
        card.append(inner)

        image = Gtk.Image()
        image.set_pixel_size(40)
        if icon:
            image.set_from_icon_name(icon)
        image.set_halign(Gtk.Align.CENTER)
        inner.append(image)

        name = Gtk.Label(xalign=0.5)
        name.set_wrap(True)
        name.set_lines(2)
        name.set_ellipsize(Pango.EllipsizeMode.END)
        name.set_justify(Gtk.Justification.CENTER)
        name.set_max_width_chars(12)
        inner.append(name)

        pct = Gtk.Label(xalign=0.5)
        pct.add_css_class("dim-label")
        inner.append(pct)

        scale = Gtk.Scale.new_with_range(Gtk.Orientation.VERTICAL, 0, 100, 1)
        scale.add_css_class("fader")
        scale.set_draw_value(False)
        scale.set_inverted(True)  # loud is up
        scale.set_vexpand(True)
        scale.set_halign(Gtk.Align.CENTER)
        scale.set_size_request(56, 170)
        inner.append(scale)

        mute = Gtk.ToggleButton()
        mute.add_css_class("flat")
        mute.set_halign(Gtk.Align.CENTER)
        mute.set_child(Gtk.Image.new_from_icon_name(MUTE_OFF))
        mute.set_tooltip_text("Mute")
        inner.append(mute)

        return {
            "card": card,
            "icon": image,
            "icon_key": None,
            "name": name,
            "pct": pct,
            "scale": scale,
            "mute": mute,
        }

    def _make_app_strip(self, index):
        strip = self._make_strip()
        strip["scale"].connect("value-changed", self._on_app_volume_changed, index)
        strip["mute"].connect("toggled", self._on_app_mute_toggled, index)
        return strip

    # ----- polling ---------------------------------------------------------

    def _tick(self):
        try:
            self._refresh()
        except Exception as exc:  # keep the mixer alive if the server hiccups
            print(f"volume-mixer: refresh failed: {exc}", file=sys.stderr)
        return GLib.SOURCE_CONTINUE

    def _refresh(self):
        pulse = self.pulse
        sinks = pulse.sink_list()
        default_name = pulse.server_info().default_sink_name
        self._sync_devices(sinks, default_name)

        default_sink = next((s for s in sinks if s.name == default_name), None)
        if default_sink is not None:
            self._sync_channel(self.master, default_sink, "master-vol")
            self._sync_mute(self.master, default_sink.mute, "master-mute")

        inputs = pulse.sink_input_list()
        self._sync_apps(inputs)

    def _sync_devices(self, sinks, default_name):
        names = [s.name for s in sinks]
        labels = [s.description or s.name for s in sinks]

        if names != self.sink_names or labels != self.sink_labels:
            self.sink_names = names
            self.sink_labels = labels
            self.updating = True
            try:
                model = Gtk.StringList.new(labels or ["(no output devices)"])
                self.device_drop.set_model(model)
                self.device_drop.set_sensitive(bool(labels))
            finally:
                self.updating = False

        if not names:
            return

        index = names.index(default_name) if default_name in names else 0
        if self.device_drop.get_selected() != index:
            self.updating = True
            try:
                self.device_drop.set_selected(index)
            finally:
                self.updating = False

    def _sync_apps(self, inputs):
        by_index = {si.index: si for si in inputs}

        for index in list(self.app_rows):
            if index not in by_index:
                self.apps_box.remove(self.app_rows[index]["card"])
                del self.app_rows[index]
                self.last_user.pop(("vol", index), None)
                self.last_user.pop(("mute", index), None)

        for index, si in by_index.items():
            if index not in self.app_rows:
                self.app_rows[index] = self._make_app_strip(index)
                self.apps_box.append(self.app_rows[index]["card"])
            row = self.app_rows[index]
            row["name"].set_text(self._app_name(si))
            self._set_strip_icon(row, self._resolve_icon(si))
            self._sync_channel(row, si, ("vol", index))
            self._sync_mute(row, si.mute, ("mute", index))

        self.placeholder.set_visible(not by_index)

    @staticmethod
    def _app_name(si):
        props = si.proplist
        return (
            props.get("application.name")
            or props.get("media.name")
            or si.name
            or "Application"
        )

    def _resolve_icon(self, si):
        return self.icons.resolve(si)

    def _set_strip_icon(self, row, resolved):
        kind, value = resolved
        try:
            ref = value if kind == "name" else (value.to_string() or repr(value))
        except Exception:
            ref = repr(value)
        key = (kind, ref)
        if row.get("icon_key") == key:
            return
        row["icon_key"] = key
        if kind == "gicon":
            row["icon"].set_from_gicon(value)
        else:
            row["icon"].set_from_icon_name(value)

    # ----- syncing widget state from the server ----------------------------

    def _sync_channel(self, row, obj, key):
        percent = round(self.pulse.volume_get_all_chans(obj) * 100)
        row["pct"].set_text(f"{percent}%")

        if time.monotonic() - self.last_user.get(key, 0) < COOLDOWN:
            return
        if abs(row["scale"].get_value() - percent) < 0.5:
            return

        self.updating = True
        try:
            row["scale"].set_value(percent)
        finally:
            self.updating = False

    def _sync_mute(self, row, muted, key):
        muted = truthy(muted)
        if time.monotonic() - self.last_user.get(key, 0) >= COOLDOWN:
            if row["mute"].get_active() != muted:
                self.updating = True
                try:
                    row["mute"].set_active(muted)
                finally:
                    self.updating = False
        icon = MUTE_ON if muted else MUTE_OFF
        row["mute"].set_child(Gtk.Image.new_from_icon_name(icon))

    # ----- user actions ----------------------------------------------------

    def _default_sink(self):
        name = self.pulse.server_info().default_sink_name
        return self.pulse.get_sink_by_name(name)

    def _on_device_selected(self, drop, _pspec):
        if self.updating:
            return
        index = drop.get_selected()
        if index == Gtk.INVALID_LIST_POSITION or index >= len(self.sink_names):
            return

        name = self.sink_names[index]
        try:
            self.pulse.sink_default_set(name)
            sink = self.pulse.get_sink_by_name(name)
            for si in self.pulse.sink_input_list():
                self.pulse.sink_input_move(si.index, sink.index)
        except Exception as exc:
            print(f"volume-mixer: could not switch output: {exc}", file=sys.stderr)
            return
        self._refresh()

    def _on_master_volume_changed(self, scale):
        if self.updating:
            return
        self.last_user["master-vol"] = time.monotonic()
        try:
            self.pulse.volume_set_all_chans(self._default_sink(), scale.get_value() / 100)
        except Exception as exc:
            print(f"volume-mixer: could not set master volume: {exc}", file=sys.stderr)

    def _on_master_mute_toggled(self, button):
        if self.updating:
            return
        self.last_user["master-mute"] = time.monotonic()
        try:
            sink = self._default_sink()
            self.pulse.sink_mute(sink.index, button.get_active())
        except Exception as exc:
            print(f"volume-mixer: could not mute master: {exc}", file=sys.stderr)

    def _on_app_volume_changed(self, scale, index):
        if self.updating:
            return
        self.last_user[("vol", index)] = time.monotonic()
        try:
            si = self.pulse.sink_input_info(index)
            self.pulse.volume_set_all_chans(si, scale.get_value() / 100)
        except pulsectl.PulseIndexError:
            pass
        except Exception as exc:
            print(f"volume-mixer: could not set app volume: {exc}", file=sys.stderr)

    def _on_app_mute_toggled(self, button, index):
        if self.updating:
            return
        self.last_user[("mute", index)] = time.monotonic()
        try:
            self.pulse.sink_input_mute(index, button.get_active())
        except pulsectl.PulseIndexError:
            pass
        except Exception as exc:
            print(f"volume-mixer: could not mute app: {exc}", file=sys.stderr)


class MixerApp(Adw.Application):
    def __init__(self, resident=False):
        super().__init__(
            application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS
        )
        self.resident = resident
        self.pulse = None
        self.window = None

    def do_activate(self):
        if self.pulse is None:
            self.pulse = pulsectl.Pulse("volume-mixer")
        if self.window is None:
            self.window = MixerWindow(self, self.pulse)
            if self.resident:
                self.window.set_visible(False)
                if _signal_pipe is not None:
                    GLib.io_add_watch(
                        _signal_pipe[0],
                        GLib.PRIORITY_DEFAULT,
                        GLib.IO_IN,
                        self._on_signal,
                    )
                return
        self.window.present()

    def _on_signal(self, fd, _condition):
        try:
            data = os.read(fd, 64)
        except BlockingIOError:
            return GLib.SOURCE_CONTINUE
        for token in data:
            if token == ord("1"):
                self.window.present()
            elif token == ord("2"):
                self.window.set_visible(False)
        return GLib.SOURCE_CONTINUE


def main():
    args = [arg for arg in sys.argv if arg != "--resident"]
    try:
        return MixerApp(resident=_RESIDENT).run(args)
    except pulsectl.PulseError as exc:
        print(f"volume-mixer: cannot connect to PipeWire/PulseAudio: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
