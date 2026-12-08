#!/bin/bash
# Removes Agent Aquarium for the current user: the Claude Code hooks (your own status line
# comes back), the systemd user service, desktop entries, icons and the app bundle.
# Your settings in ~/.claude/agent-aquarium are kept unless --purge-data is given.
# Usage: uninstall.sh [--purge-data] [--keep-bundle]
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
PURGE_DATA=0
KEEP_BUNDLE=0
for arg in "$@"; do
  case "$arg" in
    --purge-data) PURGE_DATA=1 ;;
    --keep-bundle) KEEP_BUNDLE=1 ;;
    *) echo "uninstall.sh: unknown option $arg" >&2; exit 2 ;;
  esac
done

PREFIX="${PREFIX:-$HOME/.local}"
DEST="${DEST:-$PREFIX/share/agent-aquarium}"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}"
UNIT_FILE="$CONFIG_DIR/systemd/user/agent-aquarium.service"

# The bundled node (in the installed copy, or next to this script in a build tree) removes
# only our own entries from ~/.claude/settings.json and restores the user's status line.
for node in "$DEST/bin/aquarium-node" "$HERE/bin/aquarium-node" "$HERE/../build.linux/Agent Aquarium/bin/aquarium-node"; do
  if [[ -x "$node" ]]; then
    "$node" setup-hooks --uninstall || true
    break
  fi
done

systemctl --user disable --now agent-aquarium 2>/dev/null || true
rm -f "$UNIT_FILE"
systemctl --user daemon-reload 2>/dev/null || true
rm -f "$CONFIG_DIR/autostart/agent-aquarium.desktop"
rm -f "$PREFIX/share/applications/agent-aquarium.desktop" \
      "$PREFIX/share/applications/agent-aquarium-display.desktop" \
      "$HOME/.local/share/xscreensaver/modes/agent-aquarium.desktop"
for link in "$PREFIX/bin/agent-aquarium" "$PREFIX/bin/agent-aquarium-screensaver"; do
  if [[ -L "$link" ]]; then rm -f "$link"; fi
done
rm -f "$PREFIX"/share/icons/hicolor/*/apps/agent-aquarium.png
gtk-update-icon-cache -f "$PREFIX/share/icons/hicolor" >/dev/null 2>&1 || true

if [[ "$PURGE_DATA" == "1" ]]; then
  rm -rf "$HOME/.claude/agent-aquarium" "$CONFIG_DIR/agent-aquarium"
  echo "Removed settings and session data too (--purge-data)."
fi

# Last: the running script may live inside the bundle being deleted (unlinking is fine, the
# open file stays readable to the end of the script).
if [[ "$KEEP_BUNDLE" == "0" && -d "$DEST" ]]; then
  rm -rf "$DEST"
  echo "Removed $DEST"
fi
echo "Agent Aquarium uninstalled. Restart any Claude Code sessions."
