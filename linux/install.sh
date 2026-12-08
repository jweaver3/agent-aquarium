#!/bin/bash
# Builds Agent Aquarium from source and installs it for the current user (no sudo):
#   ~/.local/share/agent-aquarium/        the app bundle (bin/, app/, share/)
#   ~/.local/bin/agent-aquarium           launcher (and agent-aquarium-screensaver)
#   ~/.local/share/applications/          desktop entries (app + full-screen display)
#   ~/.local/share/icons/hicolor/…        the icon
#   ~/.local/share/xscreensaver/modes/    the xscreensaver mode (if you run xscreensaver)
#   ~/.config/systemd/user/agent-aquarium.service   the server, enabled at login
# Then it starts the server. It does NOT touch ~/.claude/settings.json: connecting Claude
# Code happens in the app's first-run setup (or headless: agent-aquarium --connect).
# Usage: ./linux/install.sh [build-output-dir]
#   PREFIX=/somewhere    install under /somewhere instead of ~/.local
#   APP_DIR=/path        install this already-built bundle instead of building
#   AGENT_AQUARIUM_NO_LAUNCH=1   don't open the app at the end (macos install.sh opens it)
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
PREFIX="${PREFIX:-$HOME/.local}"
DEST="$PREFIX/share/agent-aquarium"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}"
UNIT_FILE="$CONFIG_DIR/systemd/user/agent-aquarium.service"

if [[ -n "${APP_DIR:-}" ]]; then
  APP="$APP_DIR"
elif [[ -x "$HERE/Agent Aquarium/bin/aquarium-node" ]]; then
  APP="$HERE/Agent Aquarium" # release tarball layout: install.sh next to the bundle
elif [[ "${SKIP_BUILD:-}" == "1" && -x "$ROOT/build.linux/Agent Aquarium/bin/aquarium-node" ]]; then
  APP="$ROOT/build.linux/Agent Aquarium"
else
  APP="$("$HERE/build.sh" "${1:-$ROOT/build.linux}" | tail -1)"
fi

if ! python3 -c 'import gi; gi.require_version("Gtk", "3.0"); gi.require_version("WebKit2", "4.1")' >/dev/null 2>&1; then
  echo "warning: Gtk/WebKitGTK not found, so the desktop app window won't open on this machine."
  echo "         Install it with: sudo apt install python3-gi gir1.2-webkit2-4.1 gir1.2-gtk-3.0"
  echo "         The server below still runs; open http://127.0.0.1:4777/ in any browser meanwhile."
fi

# Stop a running copy first: its binary is about to be replaced.
systemctl --user stop agent-aquarium 2>/dev/null || true
sleep 1 2>/dev/null || true

rm -rf "$DEST"
mkdir -p "$DEST" "$PREFIX/bin" "$PREFIX/share/applications" "$PREFIX/share/icons/hicolor" \
         "$HOME/.local/share/xscreensaver/modes" "$CONFIG_DIR/systemd/user"
cp -R "$APP/." "$DEST/"
chmod +x "$DEST/agent-aquarium" "$DEST/agent-aquarium-screensaver" "$DEST/bin/aquarium-node" 2>/dev/null || true

ln -sf "$DEST/agent-aquarium" "$PREFIX/bin/agent-aquarium"
ln -sf "$DEST/agent-aquarium-screensaver" "$PREFIX/bin/agent-aquarium-screensaver"

for entry in "$DEST/share/applications/"*.desktop; do
  sed "s|@APP_ROOT@|$DEST|g" "$entry" > "$PREFIX/share/applications/$(basename "$entry")"
done
sed "s|@APP_ROOT@|$DEST|g" "$DEST/share/xscreensaver/modes/agent-aquarium.desktop" \
  > "$HOME/.local/share/xscreensaver/modes/agent-aquarium.desktop"
cp -R "$DEST/share/icons/hicolor/." "$PREFIX/share/icons/hicolor/"
gtk-update-icon-cache -f "$PREFIX/share/icons/hicolor" >/dev/null 2>&1 || true

sed "s|@APP_ROOT@|$DEST|g" "$DEST/share/systemd/user/agent-aquarium.service" > "$UNIT_FILE"
echo "Installed $DEST"

if systemctl --user daemon-reload 2>/dev/null && systemctl --user enable --now agent-aquarium.service 2>/dev/null; then
  echo "Server started (systemd user service: agent-aquarium, http://127.0.0.1:4777)"
else
  echo "warning: could not start the systemd user service. To start the server by hand:"
  echo "         systemctl --user daemon-reload && systemctl --user enable --now agent-aquarium"
  echo "         …or just run: agent-aquarium serve"
fi

cat <<EOF

Next steps:
  1. Run Agent Aquarium and finish the short setup (it connects Claude Code, with your
     consent; your settings are backed up first). Headless alternative:
         agent-aquarium --connect
  2. Leave the scene up with the full-screen display (also in your app menu):
         agent-aquarium --display          (Esc closes it)
  3. Lock your computer while agents work (Ctrl+Alt+L on Cinnamon). In Cinnamon's
     Settings → Screensaver, turn on "Lock screen when the screensaver activates".

Settings live in ~/.claude/agent-aquarium (config.json is owner-only). Uninstall any time
with: $DEST/uninstall.sh
EOF

if [[ "${AGENT_AQUARIUM_NO_LAUNCH:-}" != "1" ]]; then
  echo "Opening Agent Aquarium…"
  if command -v setsid >/dev/null 2>&1; then
    setsid nohup "$PREFIX/bin/agent-aquarium" >/dev/null 2>&1 &
  else
    nohup "$PREFIX/bin/agent-aquarium" >/dev/null 2>&1 &
  fi
fi
