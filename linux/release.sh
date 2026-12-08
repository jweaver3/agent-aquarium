#!/bin/bash
# Builds the Linux release tarball + SHA-256, like macos/release.sh builds the DMG:
#   dist/Agent-Aquarium-<version>-linux-<arch>.tar.gz[.sha256]
# The tarball holds the bundle under "Agent Aquarium/" plus install.sh/uninstall.sh at its
# root, so extracting it and running ./install.sh installs without building.
# Usage: VERSION=1.2.3 linux/release.sh       (VERSION defaults to build.sh's 1.0.1)
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
VERSION="${VERSION:-1.0.1}"
case "$(uname -m)" in
  x86_64) ARCH=x64 ;;
  aarch64|arm64) ARCH=arm64 ;;
  *) echo "linux/release.sh: unsupported machine $(uname -m)" >&2; exit 1 ;;
esac

OUT="$ROOT/dist"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$OUT"

APP="$(VERSION="$VERSION" "$HERE/build.sh" "$ROOT/build.linux" | tail -1)"
STAGE="$TMP/stage"
mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/Agent Aquarium"
cp "$HERE/install.sh" "$HERE/uninstall.sh" "$STAGE/"
chmod +x "$STAGE/install.sh" "$STAGE/uninstall.sh"

NAME="Agent-Aquarium-$VERSION-linux-$ARCH.tar.gz"
tar -czf "$OUT/$NAME" -C "$STAGE" "Agent Aquarium" install.sh uninstall.sh
( cd "$OUT" && sha256sum "$NAME" > "$NAME.sha256" )
echo "$OUT/$NAME"
echo "$OUT/$NAME.sha256"
