#!/bin/bash
# Builds Agent Aquarium for Linux, mirroring macos/build.sh:
#   Agent Aquarium/
#     agent-aquarium              the desktop app (agent_aquarium.py: GTK/WebKit windows + tray)
#     agent-aquarium-screensaver  wrapper: agent-aquarium --screensaver (for xscreensaver)
#     bin/aquarium-node           Node single-executable app: the server, the hook and the
#                                 hook installer (server.js & co. bundled by macos/bundle.js)
#     app/                        index.html, settings.html, setup.html, thumbnails
#     share/                      desktop entries, icon, systemd user unit (templates with
#                                 @APP_ROOT@, rewritten with the install path by install.sh)
#     VERSION, Acknowledgements.txt (Node's license)
#
# Usage: linux/build.sh [output-dir]          (default: build.linux/ in the project folder)
#   NODE=/path/to/node     the Node whose runtime gets embedded (default: node on PATH, or a
#                          pinned Node 24 download, verified against SHASUMS256.txt)
#   NODE_VERSION=24.13.1   the pinned Node to download when there is no node on PATH
#   VERSION=1.0.1          version stamped into the bundle and the update check
#   GOOGLE_CLIENT_JSON=…   a Google OAuth "Desktop app" client file to bundle (default:
#                          ./google-client.json if present). Without one the build works but
#                          has no Google sign-in (iCal links still work).
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
OUT="${1:-$ROOT/build.linux}"
APP="$OUT/Agent Aquarium"
VERSION="${VERSION:-1.0.1}"
POSTJECT="postject@1.0.0-alpha.6"
SEA_FUSE="NODE_SEA_FUSE_fce680ab2cc467b6e072b8b5df1996b2"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

case "$(uname -m)" in
  x86_64) NODE_ARCH=x64 ;;
  aarch64|arm64) NODE_ARCH=arm64 ;;
  *) echo "linux/build.sh: unsupported machine $(uname -m) (need x86_64 or aarch64)" >&2; exit 1 ;;
esac

ensure_node() {
  if [[ -n "${NODE:-}" ]]; then return; fi
  if command -v node >/dev/null 2>&1; then NODE="$(command -v node)"; return; fi
  local version="${NODE_VERSION:-24.13.1}"
  local cache="${XDG_CACHE_HOME:-$HOME/.cache}/agent-aquarium"
  local dir="$cache/node-v$version-linux-$NODE_ARCH"
  if [[ ! -x "$dir/bin/node" ]]; then
    echo "     no node on PATH: downloading Node v$version (linux-$NODE_ARCH), verified by SHA-256"
    mkdir -p "$cache"
    local tarball="$cache/node-v$version-linux-$NODE_ARCH.tar.xz"
    curl -fsSL "https://nodejs.org/dist/v$version/node-v$version-linux-$NODE_ARCH.tar.xz" -o "$tarball"
    local sums="$cache/SHASUMS256-node-v$version.txt"
    curl -fsSL "https://nodejs.org/dist/v$version/SHASUMS256.txt" -o "$sums"
    local expected actual
    expected="$(grep "node-v$version-linux-$NODE_ARCH.tar.xz" "$sums" | cut -d' ' -f1)"
    actual="$(sha256sum "$tarball" | cut -d' ' -f1)"
    [[ "$expected" == "$actual" ]] || { echo "linux/build.sh: SHA-256 mismatch for the Node tarball" >&2; exit 1; }
    tar -xJf "$tarball" -C "$cache"
  fi
  NODE="$dir/bin/node"
}
ensure_node
export NODE

if ! python3 -c 'import gi; gi.require_version("Gtk", "3.0"); gi.require_version("WebKit2", "4.1")' >/dev/null 2>&1; then
  echo "     note: Gtk/WebKitGTK (python3-gi, gir1.2-webkit2-4.1) not found: the server bundle still"
  echo "           builds, but the desktop app won't open here. On Debian/Ubuntu/Linux Mint:"
  echo "           sudo apt install python3-gi gir1.2-webkit2-4.1 gir1.2-gtk-3.0"
fi

echo "Agent Aquarium $VERSION (Linux $NODE_ARCH) for $(uname -m), Node $("$NODE" -v)"
SRC="$ROOT/src"
GOOGLE_CLIENT_JSON="${GOOGLE_CLIENT_JSON:-$ROOT/google-client.json}"
rm -rf "$APP"
mkdir -p "$APP/bin" "$APP/app" "$APP/share/applications" "$APP/share/xscreensaver/modes" \
         "$APP/share/icons/hicolor/512x512/apps" "$APP/share/systemd/user"

echo "1/4  Server: bundling the JS into a Node single-executable app"
"$NODE" "$ROOT/macos/bundle.js" "$SRC" "$TMP/aquarium.js" >/dev/null
cat > "$TMP/sea.json" <<EOF
{ "main": "$TMP/aquarium.js", "output": "$TMP/blob", "disableExperimentalSEAWarning": true, "useCodeCache": true }
EOF
"$NODE" --experimental-sea-config "$TMP/sea.json" >/dev/null
cp "$NODE" "$APP/bin/aquarium-node" # cp follows the symlink if node is one (e.g. ~/.local/bin/node)
chmod u+w "$APP/bin/aquarium-node"
npx --yes "$POSTJECT" "$APP/bin/aquarium-node" NODE_SEA_BLOB "$TMP/blob" \
  --sentinel-fuse "$SEA_FUSE" >/dev/null
cp "$SRC/index.html" "$SRC/settings.html" "$SRC/setup.html" "$SRC/thumbnail@2x.png" "$APP/app/"
if [[ -f "$GOOGLE_CLIENT_JSON" ]]; then
  cp "$GOOGLE_CLIENT_JSON" "$APP/app/google-client.json"
else
  echo "     note: no google-client.json, so this build has no Google sign-in"
fi
printf '%s\n' "$VERSION" > "$APP/VERSION"

# Node's license (which also covers the libraries Node includes) has to ship with every copy
# of the runtime we embed, like the macOS build.
NODE_LICENSE="$ROOT/macos/licenses/node-$("$NODE" -v)-LICENSE.txt"
if [[ ! -f "$NODE_LICENSE" ]]; then
  echo "     fetching Node.js $("$NODE" -v)'s license for Acknowledgements.txt"
  curl -fsSL "https://raw.githubusercontent.com/nodejs/node/$("$NODE" -v)/LICENSE" -o "$NODE_LICENSE"
fi
{ printf 'Agent Aquarium includes Node.js %s (bin/aquarium-node), used under the license below.\n\n' "$("$NODE" -v)"; cat "$NODE_LICENSE"; } > "$APP/Acknowledgements.txt"

echo "2/4  Desktop app"
cp "$HERE/agent_aquarium.py" "$APP/agent-aquarium"
chmod +x "$APP/agent-aquarium"
cat > "$APP/agent-aquarium-screensaver" <<'EOF'
#!/bin/sh
# xscreensaver mode: the full-screen scene (?screensaver=1), Esc or any key/click closes it.
exec "$(dirname "$0")/agent-aquarium" --screensaver "$@"
EOF
chmod +x "$APP/agent-aquarium-screensaver"
cp "$HERE/uninstall.sh" "$APP/uninstall.sh"
chmod +x "$APP/uninstall.sh"

echo "3/4  Desktop entries, icon, service"
cp "$HERE/agent-aquarium.desktop" "$HERE/agent-aquarium-display.desktop" "$APP/share/applications/"
cp "$HERE/xscreensaver.desktop" "$APP/share/xscreensaver/modes/agent-aquarium.desktop"
cp "$HERE/agent-aquarium.service" "$APP/share/systemd/user/agent-aquarium.service"
ICON_SRC="$ROOT/brand/agent-aquarium-icon-1024.png"
[[ -f "$ICON_SRC" ]] || ICON_SRC="$ROOT/brand/agent-aquarium-512.png"
cp "$ICON_SRC" "$APP/agent-aquarium.png" # tray/workspace icon fallback next to the app
cp "$ICON_SRC" "$APP/share/icons/hicolor/512x512/apps/agent-aquarium.png"
if python3 -c 'import PIL' >/dev/null 2>&1; then
  ICON_SRC="$ICON_SRC" ICON_DIR="$APP/share/icons/hicolor" python3 - <<'PY'
import os
from PIL import Image

src = Image.open(os.environ["ICON_SRC"])
for size in (16, 24, 32, 48, 64, 128, 256):
    out = os.path.join(os.environ["ICON_DIR"], f"{size}x{size}", "apps")
    os.makedirs(out, exist_ok=True)
    src.resize((size, size), Image.LANCZOS).save(os.path.join(out, "agent-aquarium.png"))
PY
else
  echo "     note: python3-PIL not found, icon installed at 512x512 only (icon themes scale it)"
fi

echo "4/4  Smoke check: the bundled hook writes a session file"
SMOKE="$TMP/smoke-data"
printf '%s' '{"session_id":"build-smoke","hook_event_name":"PreToolUse","cwd":"/tmp/aquarium-build","tool_name":"Edit","tool_input":{"file_path":"/tmp/aquarium-build/app.js"}}' \
  | CLAUDE_LOCKSCREEN_DIR="$SMOKE" "$APP/bin/aquarium-node" agent-aquarium-hook
[[ -f "$SMOKE/sessions/build-smoke.json" ]] || { echo "linux/build.sh: smoke check failed (no session file)" >&2; exit 1; }

echo "$APP"
