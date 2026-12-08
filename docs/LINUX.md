# Agent Aquarium on Linux: technical details

For developers, security reviewers and anyone curious about exactly what the Linux build does. For the macOS app see [TECHNICAL.md](TECHNICAL.md).

Agent Aquarium keeps the same three parts on Linux — Claude Code **hooks**, a small **local server**, and an **app** that shows the page — with the macOS shell replaced by its Linux equivalents:

| macOS | Linux |
|---|---|
| `Agent Aquarium.app` (Swift/Cocoa) | `agent-aquarium` (Python 3 + GTK 3 + WebKitGTK 4.1, `linux/agent_aquarium.py`) |
| `aquarium-node` (Node SEA, Mach-O) | `bin/aquarium-node` (Node SEA, ELF; same `macos/bundle.js`) |
| LaunchAgent (`~/Library/LaunchAgents`) | systemd **user** service (`agent-aquarium.service`) |
| `.saver` screen saver in System Settings | No equivalent slot in Cinnamon/GNOME: the scene runs as its own full-screen window (`--display`, or `--screensaver` for xscreensaver) |
| Menu bar fish (`NSStatusItem`) | Tray icon (`Gtk.StatusIcon`, X11) with the same menu |
| `caffeinate -i` (keep awake) | `systemd-inhibit --what=idle` |
| Battery via `ioreg` | Battery via `/sys/class/power_supply` |
| DMG installer | `linux/install.sh` (per-user, no sudo) + release tarball |

Everything else is shared with macOS unchanged: `src/server.js`, `hook.js`, `statusline.js`, `setup-hooks.js`, `index.html`, `settings.html`, `setup.html` (the setup wizard's steps are platform-aware; the macOS steps are untouched).

## Build and install

**You need:** Linux x86_64 or arm64, Python 3 with Gtk 3 + WebKitGTK 4.1 at runtime, and either Node.js (any recent one, to embed) or an internet connection for the first build (the pinned Node 24 tarball and `postject` are fetched, SHA-256 verified for Node).

```bash
git clone https://github.com/danamsalem/agent-aquarium.git
cd agent-aquarium
./linux/install.sh          # builds, installs to ~/.local, starts the server
agent-aquarium              # first run: guided setup (connects Claude Code, with consent)
```

To build without installing: `linux/build.sh` writes `build.linux/Agent Aquarium/`. To make the release tarball + SHA-256: `VERSION=1.2.3 linux/release.sh` writes `dist/Agent-Aquarium-1.2.3-linux-x64.tar.gz`; extracting it and running `./install.sh` installs without building.

- `PREFIX=/somewhere ./linux/install.sh` installs under `/somewhere` instead of `~/.local`.
- `GOOGLE_CLIENT_JSON=… linux/build.sh` bundles a Google OAuth "Desktop app" client, exactly like the macOS build. Without it, iCal links still work.
- On Debian/Ubuntu/Linux Mint the runtime libraries are:
  `sudo apt install python3-gi gir1.2-webkit2-4.1 gir1.2-gtk-3.0`
  (the build only warns if they're missing; the server still runs headless).
- **Checks:** `node check.js` (also parses `linux/agent_aquarium.py` when python3 is around). CI builds the Linux bundle on every push.

## What it changes on your machine

Same files as macOS (see [TECHNICAL.md](TECHNICAL.md#files-on-your-mac)), plus:

| Where | What |
|---|---|
| `~/.local/share/agent-aquarium/` | The app bundle (`bin/aquarium-node`, `app/`, `agent-aquarium`, `share/`) |
| `~/.local/bin/agent-aquarium`, `agent-aquarium-screensaver` | Launchers (symlinks into the bundle) |
| `~/.config/systemd/user/agent-aquarium.service` | Starts the local server at login (`aquarium-node serve`, loopback only, port 4777) |
| `~/.local/share/applications/agent-aquarium{,-display}.desktop` | App menu entries: settings, and the full-screen display |
| `~/.local/share/xscreensaver/modes/agent-aquarium.desktop` | xscreensaver mode, if you run xscreensaver |
| `~/.config/agent-aquarium/state.json` | App state: setup done/deferred, always-on display choice (the Linux UserDefaults) |
| `~/.config/autostart/agent-aquarium.desktop` | Only if you turn on **Open at Login** in the tray menu (launches `--tray`) |

`agent-aquarium --connect` / `--disconnect` add and remove the Claude Code hooks headlessly (with the same backup-first behaviour as macOS). Quitting the app — tray menu → **Quit Agent Aquarium** — stops the server service, like the macOS app; reopening the app re-enables it. Without the systemd unit (e.g. in a container), the app spawns `aquarium-node serve` itself and stops it on quit.

Uninstall: **Uninstall Agent Aquarium…** in the tray menu, or `~/.local/share/agent-aquarium/uninstall.sh` (`--purge-data` also deletes `~/.claude/agent-aquarium`).

## Showing the scene

- **Always-on display:** tray menu → **Always-On Display**, or `agent-aquarium --display` (full screen on the chosen monitor; Esc closes). This is the Linux counterpart of the macOS always-on display, and the main way to leave the scene up.
- **Lock screen:** Cinnamon/GNOME have no plug-in slot for a web-view screen saver, so there is no System-Settings picker. Set your desktop to lock when its screen saver activates (Cinnamon: Settings → Screensaver → *Lock screen when the screensaver activates*, delay *Immediately*), then run the display mode, or bind `agent-aquarium --display` to a shortcut. The screen still locks and asks for your password as usual; Agent Aquarium only draws the picture.
- **xscreensaver:** the mode is installed in `~/.local/share/xscreensaver/modes/`; pick *Agent Aquarium* in `xscreensaver-demo`, or run `agent-aquarium --screensaver` directly.
- **Preview:** tray menu → **Preview Lock Screen**, or `agent-aquarium --preview`. Unlike macOS it isn't scaled from the real screen size; it's a normal window showing the same page.

## Limits of the Linux port (v1)

- The tray uses `Gtk.StatusIcon` (X11). On Wayland sessions without X11 tray support the menu-bar fish won't appear; everything else (windows, display mode, server, hooks) works the same. Linux Mint's Cinnamon on X11 is the tested configuration.
- Battery estimates need a battery under `/sys/class/power_supply`; desktops simply hide that card.
- The daily update check is macOS-only (it names the DMG download). Linux builds skip it unless `CLAUDE_LOCKSCREEN_UPDATE_URL` points at a Linux `latest.json`.
- The crab can't sneak under the desktop's own lock UI (that was macOS's overlay). The scene draws the same on lock, display and preview.

## Network

Identical to macOS (see [TECHNICAL.md](TECHNICAL.md#network)): nothing about your agents leaves the machine. The server still listens on `127.0.0.1:4777` only, rejects non-loopback Host headers, and accepts POSTs only as JSON. Google Fonts are still loaded by the pages themselves.
