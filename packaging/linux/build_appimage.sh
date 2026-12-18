#!/usr/bin/env bash
# Construit une AppImage portable de Grabpool.
# Construire sur la machine cible (x86_64, aarch64 ou armhf) ou fournir RUNTIME_FILE.
# Usage : packaging/linux/build_appimage.sh [DOSSIER_SORTIE]
set -euo pipefail

RACINE="$(cd "$(dirname "$0")/../.." && pwd)"
VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' "$RACINE/pyproject.toml" | head -1)"
SORTIE="${1:-$RACINE/dist/linux}"
ARCH="${ARCH:-$(uname -m)}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

STAGE="$TMP/stage"
bash "$RACINE/packaging/linux/preparer_stage.sh" "$STAGE"

APPDIR="$TMP/Grabpool.AppDir"
mkdir -p "$APPDIR/usr/lib/grabpool"
cp -r "$STAGE/opt/grabpool/app" "$APPDIR/usr/lib/grabpool/app"
cp -r "$STAGE/opt/grabpool/vendor" "$APPDIR/usr/lib/grabpool/vendor"
cp "$RACINE/assets/logo/logo-256.png" "$APPDIR/grabpool.png"

cat > "$APPDIR/grabpool.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Grabpool
Comment=Téléchargeur libre : vidéos, musiques, galeries et fichiers
Exec=AppRun
Icon=grabpool
Terminal=true
Categories=Network;FileTransfer;Utility;
StartupNotify=false
EOF

cat > "$APPDIR/AppRun" <<'EOF'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
export PYTHONPATH="$HERE/usr/lib/grabpool/vendor:$HERE/usr/lib/grabpool${PYTHONPATH:+:$PYTHONPATH}"
if [ "$#" -eq 0 ]; then set -- web; fi
exec python3 -m app "$@"
EOF
chmod +x "$APPDIR/AppRun"

TOOLS="$RACINE/packaging/linux/.tools"
mkdir -p "$TOOLS"
if [ ! -x "$TOOLS/squashfs-root/AppRun" ]; then
    case "$ARCH" in
        x86_64|amd64) TOOL_ARCH="x86_64" ;;
        aarch64|arm64) TOOL_ARCH="aarch64" ;;
        armv7l|armhf) TOOL_ARCH="armhf" ;;
        *) echo "Architecture non prise en charge : $ARCH" >&2; exit 1 ;;
    esac
    curl -fsSL -o "$TOOLS/appimagetool.AppImage" \
        "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-${TOOL_ARCH}.AppImage"
    chmod +x "$TOOLS/appimagetool.AppImage"
    (cd "$TOOLS" && rm -rf squashfs-root && ./appimagetool.AppImage --appimage-extract >/dev/null)
fi

mkdir -p "$SORTIE"
OPTIONS=(--no-appstream)
if [ -n "${RUNTIME_FILE:-}" ]; then
    OPTIONS+=(--runtime-file "$RUNTIME_FILE")
fi
ARCH="$ARCH" "$TOOLS/squashfs-root/AppRun" "${OPTIONS[@]}" "$APPDIR" "$SORTIE/Grabpool-${VERSION}-${ARCH}.AppImage"
echo "AppImage créée : $SORTIE/Grabpool-${VERSION}-${ARCH}.AppImage"
