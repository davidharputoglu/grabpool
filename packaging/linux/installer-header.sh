#!/bin/sh
# Installateur autonome de Grabpool pour Linux (x86_64, arm64, armhf).
# Usage : sh grabpool-0.1-install.sh [--dir DOSSIER] [--bin DOSSIER] [--lang CODE] [--no-desktop] [--uninstall]
set -eu

VERSION="0.1"
DIR="${HOME}/.local/share/grabpool"
BIN="${HOME}/.local/bin"
DESKTOP=1
ACTION=install
LANGUE=""

while [ $# -gt 0 ]; do
    case "$1" in
        --dir) DIR="$2"; shift 2 ;;
        --bin) BIN="$2"; shift 2 ;;
        --lang) LANGUE="$2"; shift 2 ;;
        --no-desktop) DESKTOP=0; shift ;;
        --uninstall) ACTION=uninstall; shift ;;
        -h|--help)
            echo "Installateur Grabpool $VERSION"
            echo "Options : --dir DOSSIER (défaut ~/.local/share/grabpool)"
            echo "          --bin DOSSIER (défaut ~/.local/bin)"
            echo "          --lang CODE (fr, en, es, it, pt, ar, tr, az, tk, uz, kk, ky, tt, ba, cv, sah, ug, kaa, gag, crh)"
            echo "          --no-desktop (pas de raccourci menu)"
            echo "          --uninstall (désinstaller)"
            exit 0 ;;
        *) echo "Option inconnue : $1" >&2; exit 2 ;;
    esac
done

if [ -n "$LANGUE" ]; then
    case "$LANGUE" in
        fr|en|es|it|pt|ar|tr|az|tk|uz|kk|ky|tt|ba|cv|sah|ug|kaa|gag|crh) ;;
        *) echo "Langue inconnue : $LANGUE" >&2; exit 2 ;;
    esac
fi

if [ "$ACTION" = "uninstall" ]; then
    rm -rf "$DIR" "$BIN/grabpool" \
        "${HOME}/.local/share/applications/grabpool.desktop" \
        "${HOME}/.local/share/icons/hicolor/256x256/apps/grabpool.png"
    echo "Grabpool désinstallé. Les téléchargements et ~/.grabpool sont conservés."
    exit 0
fi

if ! command -v python3 >/dev/null 2>&1; then
    echo "Python 3.11 ou plus récent est requis." >&2
    exit 1
fi
if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)'; then
    echo "Python 3.11 ou plus récent est requis." >&2
    exit 1
fi

mkdir -p "$DIR" "$BIN"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
tail -n +@LIGNE_PAYLOAD@ "$0" | tar -xz -C "$TMP"

rm -rf "$DIR/app" "$DIR/vendor"
mv "$TMP/app" "$TMP/vendor" "$DIR/"

cat > "$BIN/grabpool" <<EOF
#!/bin/sh
GRABPOOL_HOME="\${GRABPOOL_HOME:-$DIR}"
PYTHONPATH="\$GRABPOOL_HOME/vendor:\$GRABPOOL_HOME\${PYTHONPATH:+:\$PYTHONPATH}"
export PYTHONPATH
exec python3 -m app "\$@"
EOF
chmod +x "$BIN/grabpool"

if [ -n "$LANGUE" ]; then
    mkdir -p "${HOME}/.grabpool"
    if [ ! -f "${HOME}/.grabpool/config.json" ]; then
        printf '{\n  "language": "%s"\n}\n' "$LANGUE" > "${HOME}/.grabpool/config.json"
    fi
fi

if [ "$DESKTOP" = "1" ]; then
    mkdir -p "${HOME}/.local/share/applications" "${HOME}/.local/share/icons/hicolor/256x256/apps"
    cp "$TMP/grabpool.png" "${HOME}/.local/share/icons/hicolor/256x256/apps/grabpool.png"
    cat > "${HOME}/.local/share/applications/grabpool.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Grabpool
Comment=Téléchargeur libre : vidéos, musiques, galeries et fichiers
Exec=$BIN/grabpool web
Icon=grabpool
Terminal=true
Categories=Network;FileTransfer;Utility;
StartupNotify=false
EOF
fi

echo "Grabpool $VERSION installé dans $DIR."
echo "Lanceur : $BIN/grabpool"
echo "Interface web : $BIN/grabpool web"
if [ -n "$LANGUE" ]; then
    echo "Langue de l'interface : $LANGUE"
fi
echo "Ajoutez $BIN à votre PATH s'il n'y est pas déjà."
