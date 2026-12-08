#!/usr/bin/env python3
"""Agent Aquarium for Linux: the desktop app around the pages served by the built-in server.

This mirrors macos/AgentAquariumApp.swift, using GTK 3 + WebKitGTK (PyGObject) instead of Cocoa + WKWebView:

  agent-aquarium            settings window (or guided setup on first run) + tray icon
  agent-aquarium --tray     tray icon only (this is what autostart launches)
  agent-aquarium --display  the always-on full-screen scene (Esc closes)
  agent-aquarium --preview  lock screen preview in a window (Esc closes)
  agent-aquarium --screensaver  like --display with ?screensaver=1 (for xscreensaver)
  agent-aquarium --setup    the guided setup window
  agent-aquarium --connect / --disconnect   add/remove the Claude Code hooks (headless)
  agent-aquarium serve | agent-aquarium-hook | agent-aquarium-statusline | setup-hooks …
                            passed through to the bundled aquarium-node, like the macOS app

On launch it makes sure the pieces are in place, like the Swift app:
  * the status server (`aquarium-node serve`), run by the agent-aquarium systemd *user* service
    installed by linux/install.sh (without that unit, the app spawns the server itself and
    stops it when the app quits),
  * the Claude Code hooks in ~/.claude/settings.json, added only after the user agrees.
There is no Linux equivalent of the macOS .saver slot in Cinnamon/GNOME, so the scene runs as
its own full-screen window (and as an xscreensaver mode). See docs/LINUX.md.
"""
import json
import os
import pwd
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:4777"
HOME = Path.home()
APP_ROOT = Path(__file__).resolve().parent
CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config") / "agent-aquarium"
STATE_FILE = CONFIG_DIR / "state.json"
CLAUDE_SETTINGS = HOME / ".claude" / "settings.json"
UNIT_NAME = "agent-aquarium.service"
UNIT_FILE = Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config") / "systemd" / "user" / UNIT_NAME
AUTOSTART_FILE = Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config") / "autostart" / "agent-aquarium.desktop"
LOCAL_BIN = HOME / ".local" / "bin"
DESKTOP_DIR = HOME / ".local" / "share" / "applications"
XSCREENSAVER_MODES = HOME / ".local" / "share" / "xscreensaver" / "modes"
HOOK_MODE = "agent-aquarium-hook"
STATUSLINE_MODE = "agent-aquarium-statusline"

# ---------------------------------------------------------------- paths / state


def find_node() -> Path | None:
    """The bundled aquarium-node: <bundle>/bin/aquarium-node, or in a source checkout the
    build tree build.linux/Agent Aquarium/bin/aquarium-node next to this file's parent."""
    for candidate in (
        APP_ROOT / "bin" / "aquarium-node",
        APP_ROOT.parent / "build.linux" / "Agent Aquarium" / "bin" / "aquarium-node",
        APP_ROOT.parent.parent / "build.linux" / "Agent Aquarium" / "bin" / "aquarium-node",
    ):
        if candidate.exists():
            return candidate
    return None


NODE = find_node()


def icon_path() -> Path | None:
    for candidate in (
        APP_ROOT / "share" / "icons" / "hicolor" / "512x512" / "apps" / "agent-aquarium.png",
        APP_ROOT / "agent-aquarium.png",
        APP_ROOT.parent / "brand" / "agent-aquarium-512.png",
        APP_ROOT.parent.parent / "brand" / "agent-aquarium-512.png",
    ):
        if candidate.exists():
            return candidate
    return None


def load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text())
    except Exception:
        return {}


def save_state(state: dict) -> None:
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps(state, indent=2) + "\n")
    except Exception:
        pass


def app_version() -> str:
    for candidate in (APP_ROOT / "VERSION", APP_ROOT.parent / "VERSION"):
        try:
            v = candidate.read_text().strip()
            if v:
                return v
        except Exception:
            pass
    return "unknown"


# ---------------------------------------------------------------- server http


def fetch_status(timeout=2):
    try:
        with urllib.request.urlopen(BASE + "/status", timeout=timeout) as res:
            return json.loads(res.read())
    except Exception:
        return None


def post_config(patch: dict) -> None:
    try:
        req = urllib.request.Request(
            BASE + "/config",
            data=json.dumps(patch).encode(),
            headers={"content-type": "application/json"},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=3).read()
    except Exception:
        pass


def run_quiet(args, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, timeout=kw.pop("timeout", 15), **kw)


# ---------------------------------------------------------------- hooks state


def _claude_settings() -> dict:
    try:
        return json.loads(CLAUDE_SETTINGS.read_text())
    except Exception:
        return {}


def hook_commands() -> list:
    commands = []
    for groups in (_claude_settings().get("hooks") or {}).values():
        for group in groups or []:
            for hook in group.get("hooks") or []:
                if hook.get("command"):
                    commands.append(hook["command"])
    return commands


def hook_state() -> str:
    """current | moved | legacy | none, like the Swift app's HookState."""
    commands = hook_commands()
    if NODE and any(f'"{NODE}" "{HOOK_MODE}"' in c for c in commands):
        return "current"
    if any(HOOK_MODE in c for c in commands):
        return "moved"
    if any(any(m in c for m in ("lockscreen/app/hook.js", "agent-fishtank-hook")) for c in commands):
        return "legacy"
    return "none"


def usage_state() -> str:
    command = str((_claude_settings().get("statusLine") or {}).get("command") or "")
    if NODE and f'"{NODE}" "{STATUSLINE_MODE}"' in command:
        return "current"
    return "moved" if STATUSLINE_MODE in command else "none"


def set_hooks(on: bool, state: dict) -> bool:
    """Run aquarium-node setup-hooks, like the Swift app. Returns True on success."""
    if not NODE:
        return False
    if on:
        args = [str(NODE), "setup-hooks", str(NODE), HOOK_MODE]
        if state.get("usageDeclined"):
            args.append("--no-usage")
    else:
        args = [str(NODE), "setup-hooks", "--uninstall"]
    try:
        result = run_quiet(args, timeout=20)
        return result.returncode == 0
    except Exception:
        return False


# ---------------------------------------------------------------- desktop entries


def desktop_entry(name: str, exec_line: str, comment: str, extra="") -> str:
    return (
        "[Desktop Entry]\nType=Application\nVersion=1.0\n"
        f"Name={name}\nComment={comment}\nExec={exec_line}\nIcon=agent-aquarium\n"
        "Terminal=false\nCategories=Utility;\nStartupNotify=false\n" + extra
    )


def saver_installed() -> bool:
    """Linux has no saver picker: 'installed' means our launch entries exist."""
    return (XSCREENSAVER_MODES / "agent-aquarium.desktop").exists() or (
        DESKTOP_DIR / "agent-aquarium-display.desktop"
    ).exists()


def install_display_entries() -> None:
    """Write the application/xscreensaver entries (what install.sh installs as templates)."""
    app = APP_ROOT / "agent-aquarium"
    try:
        DESKTOP_DIR.mkdir(parents=True, exist_ok=True)
        XSCREENSAVER_MODES.mkdir(parents=True, exist_ok=True)
        (DESKTOP_DIR / "agent-aquarium.desktop").write_text(
            desktop_entry("Agent Aquarium", f'"{app}"', "Agent Aquarium settings"))
        (DESKTOP_DIR / "agent-aquarium-display.desktop").write_text(
            desktop_entry("Agent Aquarium Display", f'"{app}" --display',
                          "Agent Aquarium full-screen scene (always-on display)"))
        (XSCREENSAVER_MODES / "agent-aquarium.desktop").write_text(
            desktop_entry("Agent Aquarium", f'"{app}" --screensaver', "Agent Aquarium screensaver",
                          "X-Screensaver-Name=agent-aquarium\nX-Screensaver-Text=Agent Aquarium\n"))
    except Exception:
        pass


# ---------------------------------------------------------------- CLI passthroughs


def serve_passthrough(argv) -> int:
    if not NODE:
        print("agent-aquarium: aquarium-node not found (run linux/build.sh first)", file=sys.stderr)
        return 127
    os.execv(str(NODE), [str(NODE), *argv])
    return 127


def cli_connect(state, disconnect=False) -> int:
    if disconnect:
        ok = set_hooks(False, state)
        print("Removed lock screen hooks and status line." if ok else "Couldn't remove the hooks.")
    else:
        ok = set_hooks(True, state)
        print("Added lock screen hooks." if ok else "Couldn't add the hooks.")
    return 0 if ok else 1


# ---------------------------------------------------------------- GUI


def require_gtk():
    try:
        import warnings

        warnings.filterwarnings("ignore", category=DeprecationWarning)  # Gtk.StatusIcon on X11
        import gi

        gi.require_version("Gtk", "3.0")
        gi.require_version("WebKit2", "4.1")
        gi.require_version("Gdk", "3.0")
        from gi.repository import Gdk, GLib, Gtk, WebKit2  # noqa: F401

        return Gtk, Gdk, GLib, WebKit2
    except Exception as exc:  # headless machine, or WebKitGTK not installed
        print(
            f"agent-aquarium: the desktop app needs Gtk 3 + WebKitGTK 4.1 ({exc}).\n"
            "On Debian/Ubuntu/Linux Mint: sudo apt install python3-gi gir1.2-webkit2-4.1 gir1.2-gtk-3.0\n"
            "The server still runs headless: agent-aquarium serve, then open http://127.0.0.1:4777/",
            file=sys.stderr,
        )
        raise SystemExit(2)


class App:
    def __init__(self):
        self.Gtk, self.Gdk, self.GLib, self.WebKit2 = require_gtk()
        # WebKitGTK keeps its storage in ~/.local/share/<prgname>: with the default prgname
        # ("agent-aquarium") that is this app's install folder, so use the bundle id instead.
        self.GLib.set_prgname("com.danamsalem.agentaquarium")
        self.GLib.set_application_name("Agent Aquarium")
        # Our --display flag is also Gtk's own X display option: init Gtk with only the
        # program name, so it never parses our arguments (pick a display with $DISPLAY).
        self.Gtk.init(argv=[sys.argv[0]])
        self.state = load_state()
        self.settings_window = None
        self.setup_window = None
        self.preview_window = None
        self.display_window = None
        self.saver_window = None
        self.tray = None
        self.status = {}
        self.server_proc = None
        self.asked_hooks = False
        self.preview_after_setup = False
        self.setup_timer = None
        self._status_thread = None

    # ----- state helpers
    def save(self):
        save_state(self.state)

    @property
    def setup_done(self):
        # Anyone who got past the old first-run prompt keeps using the app as before; on Linux
        # the install is recorded by the setup window itself.
        return bool(self.state.get("setupDone") or self.state.get("saverPrompted"))

    # ----- server management (mirror of the Swift app's LaunchAgent handling)
    def ensure_server(self) -> bool:
        if fetch_status(timeout=1):
            return True
        if UNIT_FILE.exists():
            try:
                run_quiet(["systemctl", "--user", "enable", "--now", UNIT_NAME], timeout=20)
            except Exception:
                pass
        elif NODE:
            # Another instance may be starting (the service on a slow boot): give it a moment
            # before spawning our own, so the two don't fight over the port.
            for _ in range(10):
                if fetch_status(timeout=1):
                    return True
                time.sleep(0.2)
            try:
                self.server_proc = subprocess.Popen(
                    [str(NODE), "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    start_new_session=True)
            except Exception:
                pass
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if fetch_status(timeout=1):
                if self.server_proc is not None and self.server_proc.poll() is not None:
                    self.server_proc = None  # lost the race to another instance; that one serves now
                return True
            time.sleep(0.2)
        return fetch_status(timeout=1) is not None

    def stop_server(self):
        if self.server_proc:
            self.server_proc.terminate()
            self.server_proc = None
        elif UNIT_FILE.exists():
            try:
                run_quiet(["systemctl", "--user", "stop", UNIT_NAME], timeout=10)
            except Exception:
                pass

    def quit_app(self):
        # Quitting turns Agent Aquarium off, like the macOS app: the server stops, so the
        # display/screensaver shows nothing until the app is opened again. Reopening the
        # app (or the unit at next login, if enabled) brings it back.
        self.stop_server()
        self.Gtk.main_quit()

    # ----- web views
    def make_webview(self, handlers, on_finished=None, on_failed=None):
        Gtk, WebKit2 = self.Gtk, self.WebKit2
        webview = WebKit2.WebView()
        manager = webview.get_user_content_manager()
        for name in handlers:
            # WebKitGTK 4.1 renamed add_script_message_handler to register_script_message_handler
            # and moved the script-message-received signal from the web view to the manager.
            register = getattr(manager, "register_script_message_handler", None)
            if register is not None:
                register(name)
                manager.connect(f"script-message-received::{name}", self._on_script_message(name))
            else:
                manager.add_script_message_handler(name)
                webview.connect(f"script-message-received::{name}", self._on_script_message(name))
        if on_finished:
            webview.connect("load-changed", lambda _w, ev: on_finished(webview) if ev == WebKit2.LoadEvent.FINISHED else None)
        if on_failed:
            webview.connect("load-failed", lambda *_a: self._retry(webview, on_failed) or False)
        webview.connect("context-menu", lambda *_a: True)  # no right-click menu over the scene/settings
        return webview

    def _retry(self, webview, on_failed):
        on_failed(webview)
        return False

    def _on_script_message(self, name):
        def handler(_manager, value):
            try:
                # WebKitGTK 4.1 gives a JavascriptValue; PyGObject may wrap it in a
                # JavascriptResult (get_js_value). Either way, str() it like the JS side sent it.
                if hasattr(value, "get_js_value"):
                    value = value.get_js_value()
                payload = value.to_string() if hasattr(value, "to_string") else str(value)
            except Exception:
                payload = ""
            self.handle_message(name, payload)
        return handler

    def run_js(self, webview, script):
        if webview is None:
            return
        # evaluate_javascript is the WebKitGTK 4.1 spelling; run_javascript is the older one.
        try:
            if hasattr(webview, "evaluate_javascript"):
                webview.evaluate_javascript(script, -1, None, None)
            else:
                webview.run_javascript(script)
        except Exception:
            pass

    def handle_message(self, name, payload):
        if name == "preview":
            self.show_preview()
        elif name == "alwaysOn":
            try:
                self.set_always_on(int(float(payload)))
            except (TypeError, ValueError):
                pass
        elif name == "saver":
            if payload.strip().strip('"') == "readd":
                install_display_entries()
                self.send_saver_state()
            elif payload.strip().strip('"') == "setup":
                self.show_setup()
        elif name == "setup":
            self.handle_setup(payload.strip().strip('"'))

    # ----- generic window helpers
    def set_window_icon(self, window):
        icon = icon_path()
        if icon:
            try:
                window.set_icon_from_file(str(icon))
            except Exception:
                pass

    def connecting_page(self, webview):
        webview.load_html(
            "<body style=\"font:15px sans-serif;color:#888;display:grid;place-items:center;height:90vh;"
            "text-align:center;background:#062a4a\">"
            "<div><b style=\"color:#d97757\">Connecting to the Agent Aquarium server…</b><br>"
            "If this doesn't go away, quit and reopen Agent Aquarium.</div></body>", None)

    # ----- settings window
    def show_settings(self):
        Gtk = self.Gtk
        if not self.setup_done:
            return self.show_setup()
        if self.settings_window is not None:
            self.settings_window.show_all()
            self.settings_window.present()
            self.check_hooks_once()
            return
        window = Gtk.Window(title="Agent Aquarium")
        window.set_default_size(1040, 760)
        window.set_size_request(680, 520)
        self.set_window_icon(window)
        retry = {"timer": None}

        def finished(wv):
            self.send_displays()
            self.send_saver_state()

        def failed(wv):
            self.connecting_page(wv)
            if retry["timer"]:
                self.GLib.source_remove(retry["timer"])
            retry["timer"] = self.GLib.timeout_add(3000, lambda: (wv.load_uri(BASE + "/settings"), False)[1])

        webview = self.make_webview(["preview", "alwaysOn", "saver"], on_finished=finished, on_failed=failed)
        window.add(webview)
        webview.load_uri(BASE + "/settings")
        window.connect("delete-event", lambda *_a: self._hide_settings(window))
        self.settings_window = window
        self._settings_webview = webview
        window.show_all()
        self.check_hooks_once()

    def _hide_settings(self, window):
        # Closing the window leaves the tray fish, like the macOS app leaving the Dock.
        if self.tray is not None:
            window.hide()
            return True
        return False

    # ----- displays / always-on
    def monitors(self):
        """[(id, name, connector, monitor)] primary first; ids are what the settings page sends."""
        display = self.Gdk.Display.get_default()
        if display is None:
            return []
        # Gtk 3's get_primary_monitor() returns the Monitor itself, not an index.
        try:
            primary = display.get_primary_monitor()
        except Exception:
            primary = None
        indexed = []
        for mon_idx in range(display.get_n_monitors()):
            monitor = display.get_monitor(mon_idx)
            if monitor is not None:
                indexed.append((mon_idx, monitor))
        if primary is not None:
            indexed.sort(key=lambda pair: 0 if pair[1] == primary else 1)
        monitors = []
        for out_id, (mon_idx, monitor) in enumerate(indexed, start=1):
            connector = ""
            try:
                connector = monitor.get_connector() or ""
            except Exception:
                pass
            name = connector or (monitor.get_model() if hasattr(monitor, "get_model") else "") or f"Display {out_id}"
            if primary is not None and monitor == primary:
                name += " (main display)"
            monitors.append((out_id, name, connector or str(mon_idx), monitor))
        return monitors

    def send_displays(self):
        webview = getattr(self, "_settings_webview", None)
        if webview is None:
            return
        current_connector = self.state.get("alwaysOnDisplay")
        current_id = 0
        displays = []
        for out_id, name, connector, _monitor in self.monitors():
            displays.append({"id": out_id, "name": name})
            if self.display_window is not None and connector == current_connector:
                current_id = out_id
        payload = json.dumps({"displays": displays, "current": current_id})
        self.run_js(webview, f"window.setDisplays && window.setDisplays({payload})")

    def set_always_on(self, out_id):
        monitors = {m[0]: m for m in self.monitors()}
        if out_id == 0 or out_id not in monitors:
            self.state["alwaysOnDisplay"] = ""
            self.save()
            if self.display_window is not None:
                self.display_window.destroy()
                self.display_window = None
            return
        _id, _name, connector, monitor = monitors[out_id]
        self.state["alwaysOnDisplay"] = connector
        self.save()
        self.show_display(monitor, connector)

    def update_always_on(self):
        connector = self.state.get("alwaysOnDisplay")
        if not connector:
            return
        for _id, _name, conn, monitor in self.monitors():
            if conn == connector:
                self.show_display(monitor)
                return

    def send_saver_state(self):
        webview = getattr(self, "_settings_webview", None)
        if webview is None:
            return
        installed = "true" if saver_installed() else "false"
        self.run_js(webview, f'window.setSaverState && window.setSaverState({{installed:{installed}, platform:"linux"}})')

    # ----- full-screen windows (display / preview / screensaver)
    def show_display(self, monitor=None, connector=None):
        Gtk = self.Gtk
        if self.display_window is not None:
            old = self.display_window
            self.display_window = None  # its destroy handler must not clear a fresh choice
            old.destroy()
        window = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
        window.set_decorated(False)
        window.set_keep_above(True)
        window.set_title("Agent Aquarium")
        window_retry = [None]

        def failed(_wv):
            webview.load_html("<body style='background:#000'></body>", None)
            if window_retry[0]:
                self.GLib.source_remove(window_retry[0])
            window_retry[0] = self.GLib.timeout_add(
                3000, lambda: (webview.load_uri(BASE + "/?display=1"), False)[1])

        webview = self.make_webview([], on_failed=failed)
        webview.connect("key-press-event", self._on_key(window))
        window.connect("key-press-event", self._on_key(window))
        window.add(webview)
        if monitor is not None:
            try:
                geom = monitor.get_geometry()
                window.move(geom.x, geom.y)
            except Exception:
                pass
        window.fullscreen()
        webview.load_uri(BASE + "/?display=1")
        window.show_all()
        self.display_window = window

        def closed(*_a):
            if window_retry[0]:
                self.GLib.source_remove(window_retry[0])
            if self.display_window is window:
                self.display_window = None
                if connector is not None and self.state.get("alwaysOnDisplay") == connector:
                    self.state["alwaysOnDisplay"] = ""
                    self.save()
                    self.send_displays()

        window.connect("destroy", closed)
        return window

    def _on_key(self, window):
        def handler(_widget, event):
            if event.keyval == self.Gdk.KEY_Escape:
                window.destroy()
                return True
            return False
        return handler

    def show_preview(self):
        Gtk = self.Gtk
        if self.preview_window is not None:
            self.preview_window.present()
            return
        window = Gtk.Window(title="Lock Screen Preview")
        self.set_window_icon(window)
        display = self.Gdk.Display.get_default()
        monitor = display.get_primary_monitor() if display else None
        geom = monitor.get_geometry() if monitor is not None else None
        width = int(geom.width * 0.75) if geom else 900
        height = int(width * geom.height / geom.width) if geom and geom.width else 600
        window.set_default_size(width, height)
        try:
            full_name = pwd.getpwnam(os.environ.get("USER", "")).pw_gecos.split(",")[0] or os.environ.get("USER", "")
        except Exception:
            full_name = os.environ.get("USER", "")
        url = BASE + "/?preview=1&user=" + urllib.parse.quote(full_name)
        webview = self.make_webview([], on_failed=lambda wv: self.connecting_page(wv))
        webview.connect("key-press-event", self._on_key(window))
        window.connect("key-press-event", self._on_key(window))
        window.add(webview)
        webview.load_uri(url)
        window.connect("destroy", lambda *_a: setattr(self, "preview_window", None))
        self.preview_window = window
        window.show_all()
        return window

    def show_screensaver(self):
        Gtk = self.Gtk
        if self.saver_window is not None:
            self.saver_window.destroy()
        window = Gtk.Window()
        window.set_decorated(False)
        window.set_title("Agent Aquarium")
        webview = self.make_webview([], on_failed=lambda wv: (
            wv.load_html("<body style='background:#000'></body>", None),
            self.GLib.timeout_add(3000, lambda: (wv.load_uri(BASE + "/?screensaver=1"), False)[1])))
        window.connect("key-press-event", self._on_key(window))
        window.connect("button-press-event", lambda *_a: (window.destroy(), True)[1])
        webview.connect("key-press-event", self._on_key(window))
        webview.connect("button-press-event", lambda *_a: (window.destroy(), True)[1])
        window.add(webview)
        window.fullscreen()
        webview.load_uri(BASE + "/?screensaver=1")
        window.connect("destroy", lambda *_a: setattr(self, "saver_window", None))
        self.saver_window = window
        window.show_all()
        return window

    # ----- setup window
    def show_setup(self):
        Gtk = self.Gtk
        if self.setup_window is not None:
            self.setup_window.show_all()
            self.setup_window.present()
            return
        window = Gtk.Window(title="Set Up Agent Aquarium")
        window.set_default_size(440, 640)
        self.set_window_icon(window)
        webview = self.make_webview(
            ["setup"],
            on_finished=lambda _wv: self.send_setup_state(),
            on_failed=lambda wv: (
                self.connecting_page(wv),
                self.GLib.timeout_add(1000, lambda: (wv.load_uri(BASE + "/setup"), False)[1])))
        window.add(webview)
        webview.load_uri(BASE + "/setup")
        self.setup_window = window
        self._setup_webview = webview
        self.setup_timer = self.GLib.timeout_add(2000, lambda: (self.send_setup_state(), True)[1])
        window.connect("destroy", self._setup_closed)
        window.show_all()

    def _setup_closed(self, *_a):
        if self.setup_timer:
            self.GLib.source_remove(self.setup_timer)
            self.setup_timer = None
        if hook_state() == "none":
            self.state["hooksDeclined"] = True
            self.save()
        self.setup_window = None
        show_preview = self.preview_after_setup
        self.preview_after_setup = False
        if self.setup_done:
            self.show_settings()
        if show_preview:
            self.show_preview()

    def send_setup_state(self):
        webview = getattr(self, "_setup_webview", None)
        if webview is None:
            return
        payload = json.dumps({
            "claude": hook_state() == "current",
            "saver": saver_installed(),
            "required": not self.setup_done,
            "pane": "Screensaver",
            "platform": "linux",
        })
        self.run_js(webview, f"window.setSetupState && window.setSetupState({payload})")

    def handle_setup(self, action):
        if action == "state":
            self.send_setup_state()
        elif action == "connect":
            self.state["hooksDeclined"] = False
            self.state["usageAsked"] = True
            self.save()
            if not set_hooks(True, self.state):
                self.error_dialog("Couldn't add the Claude Code hooks",
                                  "aquarium-node setup-hooks failed. See ~/.claude/agent-aquarium/server.log")
            self.send_setup_state()
        elif action == "skipConnect":
            self.state["hooksDeclined"] = True
            self.save()
        elif action == "saver":
            install_display_entries()
            self.show_display()
        elif action == "readd":
            install_display_entries()
            self.send_setup_state()
            self.send_saver_state()
        elif action == "lock":
            self.open_screensaver_settings()
        elif action == "finishPreview":
            self.preview_after_setup = True
            self.finish_setup()
        elif action == "finish":
            self.finish_setup()
        elif action == "quit":
            self.quit_app()

    def finish_setup(self):
        self.state["setupDone"] = True
        self.state["saverPrompted"] = True
        self.save()
        if self.setup_window is not None:
            self.setup_window.destroy()

    def open_screensaver_settings(self):
        for args in (["cinnamon-settings", "screensaver"], ["gnome-control-center", "screensaver"],
                     ["xfce4-settings-manager"], ["xdg-open", "about:blank"]):
            if shutil.which(args[0]):
                try:
                    subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return
                except Exception:
                    continue

    # ----- dialogs (mirror of the Swift app's alerts)
    def confirm(self, title, text, buttons):
        dialog = self.Gtk.MessageDialog(message_type=self.Gtk.MessageType.QUESTION,
                                        buttons=self.Gtk.ButtonsType.NONE,
                                        text=title)
        dialog.format_secondary_text(text)
        for label, response in buttons:
            dialog.add_button(label, response)
        result = dialog.run()
        dialog.destroy()
        return result

    def error_dialog(self, title, text):
        dialog = self.Gtk.MessageDialog(message_type=self.Gtk.MessageType.ERROR,
                                        buttons=self.Gtk.ButtonsType.OK, text=title)
        dialog.format_secondary_text(text)
        dialog.run()
        dialog.destroy()

    def check_hooks_once(self):
        if self.asked_hooks or not self.setup_done:
            return
        self.asked_hooks = True
        state = hook_state()
        if state == "current":
            if usage_state() == "moved":
                set_hooks(True, self.state)
            elif usage_state() == "none" and not self.state.get("usageAsked"):
                self.ask_usage()
        elif state == "moved":
            set_hooks(True, self.state)
        elif state == "legacy":
            self.ask_connect(from_script=True)
        elif state == "none" and not self.state.get("hooksDeclined"):
            self.ask_connect(from_script=False)

    def ask_connect(self, from_script):
        text = (
            "Your Claude Code hooks still point at an older install. Agent Aquarium can switch them to the "
            "hook built into this app.\n\n" if from_script else
            "To show what your sessions are doing, Agent Aquarium adds a hook to Claude Code's settings "
            "(~/.claude/settings.json). ") + (
            "On events such as a prompt, a tool call or a finished turn, the hook saves that session's state "
            "in ~/.claude/agent-aquarium on this computer. To show your Claude plan usage, it also sets a "
            "status line command that saves those numbers and then runs your own status line, so yours looks "
            "the same. Nothing is sent anywhere. Your settings file is backed up first "
            "(settings.json.bak-lockscreen).\n\nRestart running Claude Code sessions afterwards. "
            "You can remove all of it any time from the Agent Aquarium menu.")
        result = self.confirm("Switch hooks" if from_script else "Connect Claude Code?", text,
                              [("Switch Hooks" if from_script else "Connect Claude Code", 1), ("Not Now", 2)])
        if result == 1:
            self.state["hooksDeclined"] = False
            self.state["usageAsked"] = True
            self.save()
            set_hooks(True, self.state)
        else:
            self.state["hooksDeclined"] = True
            self.save()

    def ask_usage(self):
        self.state["usageAsked"] = True
        self.save()
        result = self.confirm(
            "Show your Claude plan usage on the lock screen?",
            "Agent Aquarium can show how much of your 5-hour and weekly limits you've used (updated when "
            "you use claude in a terminal). Claude Code only shares those numbers with its status line, so "
            "Agent Aquarium sets a status line command in ~/.claude/settings.json that saves them on this "
            "computer and then runs your own status line, so yours looks the same. Nothing is sent anywhere.\n\n"
            "Restart running Claude Code sessions afterwards. You can turn it off any time from the Agent "
            "Aquarium menu.",
            [("Show Plan Usage", 1), ("Not Now", 2)])
        self.state["usageDeclined"] = result != 1
        self.save()
        if result == 1:
            set_hooks(True, self.state)
            post_config({"showUsage": True})

    def toggle_hooks(self):
        if hook_state() == "current":
            result = self.confirm(
                "Disconnect Claude Code?",
                "This removes Agent Aquarium's hooks from ~/.claude/settings.json and puts your own status "
                "line back. The lock screen will stop showing your sessions.",
                [("Disconnect", 1), ("Cancel", 2)])
            if result == 1 and set_hooks(False, self.state):
                self.state["hooksDeclined"] = True
                self.save()
        else:
            self.ask_connect(from_script=hook_state() == "legacy")

    def toggle_usage(self):
        connected = bool((self.status.get("usage") or {}).get("connected"))
        if connected:
            if NODE:
                run_quiet([str(NODE), "setup-hooks", str(NODE), HOOK_MODE, "--no-usage"], timeout=20)
            self.state["usageDeclined"] = True
            self.save()
            post_config({"showUsage": False})
        else:
            self.state["usageDeclined"] = False
            self.state["usageAsked"] = True
            self.save()
            set_hooks(True, self.state)
            post_config({"showUsage": True})

    # ----- tray (the menu bar fish)
    def live_sessions(self, status):
        now = status.get("now") or 0
        live = []
        for s in status.get("sessions") or []:
            state = s.get("state") or "idle"
            updated = s.get("updated_at") or 0
            done_at = s.get("done_at") or updated
            if state == "idle":
                continue
            if (now - done_at >= 10 * 60e3) if state == "done" else (now - updated >= 45 * 60e3):
                continue
            working = state in ("working", "thinking")
            active = now - updated <= (5 if state == "thinking" else 20) * 60e3
            rank = 0 if state == "waiting" else 1 if (working and active) else 2.5 if working else 2
            live.append((rank, -updated, s, working, active))
        live.sort(key=lambda item: (item[0], item[1]))
        return [(s, working, active) for _r, _u, s, working, active in live]

    def headline(self, status):
        live = self.live_sessions(status)
        if any(s.get("state") == "waiting" for s, _w, _a in live):
            return "claude needs you"
        if any(a for _s, w, a in live if w):
            return "claude is working"
        if any(w for _s, w, _a in live):
            return "claude is working"
        if any(s.get("state") == "done" for s, _w, _a in live):
            return "claude is done"
        return "no agents running"

    def start_tray(self):
        Gtk = self.Gtk
        icon = Gtk.StatusIcon()
        path = icon_path()
        if path:
            icon.set_from_file(str(path))
        else:
            icon.set_from_icon_name("image-missing")
        icon.set_tooltip_text("Agent Aquarium")
        icon.connect("popup-menu", self._tray_popup)
        icon.connect("activate", lambda *_a: self.show_settings() if self.setup_done else self.show_setup())
        self.tray = icon
        self.refresh_tray()
        self.GLib.timeout_add(3000, lambda: (self.refresh_tray(), True)[1])

    def refresh_tray(self):
        def work():
            status = fetch_status()
            self.GLib.idle_add(lambda: self._tray_updated(status))
        thread = threading.Thread(target=work, daemon=True)
        thread.start()
        return True

    def _tray_updated(self, status):
        self.status = status or {}
        if self.tray is not None:
            if status:
                self.tray.set_tooltip_text("Agent Aquarium: " + self.headline(status))
            else:
                self.tray.set_tooltip_text("Agent Aquarium: server isn't running")
        return False

    def _tray_popup(self, icon, button, time):
        Gtk = self.Gtk
        menu = Gtk.Menu()
        status = self.status or {}
        offline = not status
        config = status.get("config") or {}
        live = self.live_sessions(status) if status else []
        headline = self.headline(status) if status else "The lock screen server isn't running"
        head = Gtk.MenuItem(label=headline[:1].upper() + headline[1:])
        head.set_sensitive(False)
        menu.append(head)
        for s, _working, _active in live[:6]:
            state = s.get("state") or ""
            dot = "⚠ " if state == "waiting" else "● " if state in ("working", "thinking") else "✓ "
            text = s.get("action") or ""
            label = f"{s.get('project') or 'claude'}: {text}" if text else (s.get("project") or "claude")
            if len(label) > 60:
                label = label[:59] + "…"
            item = Gtk.MenuItem(label=dot + label)
            item.set_sensitive(False)
            menu.append(item)
        update = status.get("update")
        if update and update.get("url"):
            item = Gtk.MenuItem(label=f"Update Available: Agent Aquarium {update.get('version')}…")
            item.connect("activate", lambda *_a: self._open(update["url"]))
            menu.append(item)
        menu.append(Gtk.SeparatorMenuItem())

        awake = status.get("awake") or {}
        item = Gtk.CheckMenuItem(label="Keep Computer Awake While Agents Work")
        item.set_active(bool(awake.get("on")))
        item.set_sensitive(not offline)
        item.connect("toggled", lambda w: post_config({"keepAwake": w.get_active()}) if w.get_active() != bool(awake.get("on")) else None)
        menu.append(item)
        if awake.get("on") and awake.get("holding"):
            n = awake.get("working") or 0
            item = Gtk.MenuItem(label=f"Keeping your computer awake: {n} {'agent' if n == 1 else 'agents'} working")
            item.set_sensitive(False)
            menu.append(item)

        message = config.get("customText") or ""
        message_menu = Gtk.Menu()
        for preset in (config.get("presets") or [])[:12]:
            item = Gtk.CheckMenuItem(label=preset)
            item.set_active(preset == message)
            item.connect("activate", lambda *_a, p=preset: post_config({"customText": p}))
            message_menu.append(item)
        if message_menu.get_children():
            message_menu.append(Gtk.SeparatorMenuItem())
        item = Gtk.MenuItem(label="Type a Message…")
        item.connect("activate", lambda *_a: self._type_message(message))
        message_menu.append(item)
        item = Gtk.MenuItem(label="Clear Message")
        item.set_sensitive(bool(message))
        item.connect("activate", lambda *_a: post_config({"customText": ""}))
        message_menu.append(item)
        item = Gtk.MenuItem(label="Away Message" if not message else f"Away Message: {message[:30]}")
        item.set_submenu(message_menu)
        item.set_sensitive(not offline)
        menu.append(item)

        theme_menu = Gtk.Menu()
        for theme in config.get("themes") or []:
            label = "Retro pixel" if theme == "pixel" else theme[:1].upper() + theme[1:]
            item = Gtk.CheckMenuItem(label=label)
            item.set_active(theme == config.get("theme"))
            item.connect("activate", lambda *_a, t=theme: post_config({"theme": t}))
            theme_menu.append(item)
        item = Gtk.MenuItem(label="Theme")
        item.set_submenu(theme_menu)
        item.set_sensitive(not offline)
        menu.append(item)

        item = Gtk.MenuItem(label="Always-On Display")
        item.set_submenu(self._display_menu())
        menu.append(item)
        menu.append(Gtk.SeparatorMenuItem())

        item = Gtk.MenuItem(label="Start Screen Saver")
        item.connect("activate", lambda *_a: self.show_screensaver())
        menu.append(item)
        item = Gtk.MenuItem(label="Preview Lock Screen")
        item.connect("activate", lambda *_a: self.show_preview())
        menu.append(item)
        item = Gtk.MenuItem(label="Open Settings…")
        item.connect("activate", lambda *_a: self.show_settings() if self.setup_done else self.show_setup())
        menu.append(item)
        menu.append(Gtk.SeparatorMenuItem())

        current = hook_state() == "current"
        item = Gtk.MenuItem(label="Disconnect Claude Code…" if current else "Connect Claude Code…")
        item.connect("activate", lambda *_a: self.toggle_hooks())
        menu.append(item)
        usage_connected = bool((status.get("usage") or {}).get("connected"))
        item = Gtk.CheckMenuItem(label="Show Plan Usage")
        item.set_active(usage_connected)
        item.set_sensitive(current)
        item.connect("toggled", lambda w: self._usage_toggled(w, usage_connected))
        menu.append(item)
        item = Gtk.CheckMenuItem(label="Open at Login")
        item.set_active(AUTOSTART_FILE.exists())
        item.connect("toggled", lambda w: self._toggle_autostart(w.get_active()))
        menu.append(item)
        item = Gtk.MenuItem(label="Uninstall Agent Aquarium…")
        item.connect("activate", lambda *_a: self.uninstall())
        menu.append(item)
        item = Gtk.MenuItem(label="Quit Agent Aquarium")
        item.connect("activate", lambda *_a: self.quit_app())
        menu.append(item)

        menu.show_all()
        # Gtk.StatusIcon is X11-only legacy API; position_menu places the popup at the icon.
        menu.popup(None, None, Gtk.StatusIcon.position_menu, icon, button, time)

    def _usage_toggled(self, item, was_connected):
        if item.get_active() != was_connected:
            self.toggle_usage()
            self.refresh_tray()

    def _open(self, url):
        if shutil.which("xdg-open"):
            subprocess.Popen(["xdg-open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _display_menu(self):
        Gtk = self.Gtk
        menu = Gtk.Menu()
        current = self.state.get("alwaysOnDisplay") or ""
        item = Gtk.CheckMenuItem(label="Off")
        item.set_active(self.display_window is None)
        item.connect("activate", lambda *_a: self.set_always_on(0))
        menu.append(item)
        menu.append(Gtk.SeparatorMenuItem())
        for out_id, name, connector, _monitor in self.monitors():
            item = Gtk.CheckMenuItem(label=name)
            item.set_active(self.display_window is not None and connector == current)
            item.connect("activate", lambda *_a, i=out_id: self.set_always_on(i))
            menu.append(item)
        item = Gtk.MenuItem(label="Shows the scene full screen all the time. Esc closes it.")
        item.set_sensitive(False)
        menu.append(item)
        return menu

    def _toggle_autostart(self, on):
        app = APP_ROOT / "agent-aquarium"
        try:
            if on:
                AUTOSTART_FILE.parent.mkdir(parents=True, exist_ok=True)
                AUTOSTART_FILE.write_text(
                    "[Desktop Entry]\nType=Application\nName=Agent Aquarium\n"
                    f'Exec="{app}" --tray\nIcon=agent-aquarium\nTerminal=false\n'
                    "X-GNOME-Autostart-enabled=true\n")
            elif AUTOSTART_FILE.exists():
                AUTOSTART_FILE.unlink()
        except Exception:
            pass

    def _type_message(self, current):
        Gtk = self.Gtk
        dialog = Gtk.Dialog(title="Away message", flags=Gtk.DialogFlags.MODAL)
        dialog.set_default_size(340, -1)
        entry = Gtk.Entry()
        entry.set_text(current or "")
        entry.set_placeholder_text("Back in 10 min")
        dialog.vbox.pack_start(entry, False, False, 8)
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("Show", Gtk.ResponseType.OK)
        dialog.show_all()
        if dialog.run() == Gtk.ResponseType.OK:
            post_config({"customText": entry.get_text().strip()[:140]})
        dialog.destroy()

    def uninstall(self):
        result = self.confirm(
            "Uninstall Agent Aquarium?",
            "This removes the Claude Code hooks (your own status line comes back), stops and disables the "
            "background server service, and removes the desktop entries, tray autostart and icons.\n\n"
            "Your settings in ~/.claude/agent-aquarium are kept; delete that folder and "
            f"{APP_ROOT} to remove everything.",
            [("Uninstall", 1), ("Cancel", 2)])
        if result != 1:
            return
        set_hooks(False, self.state)
        try:
            run_quiet(["systemctl", "--user", "disable", "--now", UNIT_NAME], timeout=20)
        except Exception:
            pass
        for path in (UNIT_FILE, AUTOSTART_FILE,
                     DESKTOP_DIR / "agent-aquarium.desktop", DESKTOP_DIR / "agent-aquarium-display.desktop",
                     XSCREENSAVER_MODES / "agent-aquarium.desktop",
                     LOCAL_BIN / "agent-aquarium", LOCAL_BIN / "agent-aquarium-screensaver"):
            try:
                if path.is_symlink() or path.exists():
                    path.unlink()
            except Exception:
                pass
        try:
            run_quiet(["systemctl", "--user", "daemon-reload"], timeout=10)
        except Exception:
            pass
        self.error_dialog("Agent Aquarium uninstalled",
                          "The hooks, service and desktop entries are removed. Restart any Claude Code "
                          "sessions. You can delete ~/.claude/agent-aquarium and the app folder to finish.")
        self.quit_app()

    # ----- run modes
    def run_gui(self, mode):
        self.ensure_server()
        Gtk = self.Gtk
        if mode in ("display", "screensaver", "preview"):
            window = {"display": self.show_display, "screensaver": self.show_screensaver,
                      "preview": self.show_preview}[mode]()
            window.connect("destroy", lambda *_a: Gtk.main_quit())
            Gtk.main()
            return 0
        self.start_tray()
        if mode == "tray":
            pass
        elif mode == "setup":
            self.show_setup()
        elif self.setup_done:
            self.show_settings()
        else:
            self.show_setup()
        self.update_always_on()
        try:
            Gtk.main()
        except KeyboardInterrupt:
            pass
        return 0


def main(argv):
    args = argv[1:]
    passthrough = ("serve", "agent-aquarium-hook", "agent-aquarium-statusline", "setup-hooks")
    if args and args[0] in passthrough:
        return serve_passthrough(args)
    state = load_state()
    if args and args[0] in ("--connect", "connect"):
        return cli_connect(state, disconnect=False)
    if args and args[0] in ("--disconnect", "disconnect"):
        return cli_connect(state, disconnect=True)
    if args and args[0] in ("--status", "status"):
        status = fetch_status()
        print(json.dumps(status, indent=2) if status else "Agent Aquarium server isn't running")
        return 0 if status else 1
    if args and args[0] in ("--version", "-V", "version"):
        print(f"Agent Aquarium (Linux) {app_version()}")
        return 0
    if args and args[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    mode = "default"
    if args:
        flag = args[0]
        mapping = {"--tray": "tray", "--display": "display", "--preview": "preview",
                   "--screensaver": "screensaver", "--setup": "setup"}
        mode = mapping.get(flag, "default")
    app = App()
    return app.run_gui(mode)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
