#!/usr/bin/env bash
# Construit le paquet Debian/Ubuntu (architecture « all », compatible PC et Raspberry Pi).
# Usage : packaging/linux/build_deb.sh [DOSSIER_SORTIE]
set -euo pipefail

RACINE="$(cd "$(dirname "$0")/../.." && pwd)"
VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' "$RACINE/pyproject.toml" | head -1)"
SORTIE="${1:-$RACINE/dist/linux}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

STAGE="$TMP/grabpool_${VERSION}_all"
bash "$RACINE/packaging/linux/preparer_stage.sh" "$STAGE"
rm -f "$STAGE/.grabpool-version"

mkdir -p "$STAGE/DEBIAN"
TAILLE="$(du -sk "$STAGE" | cut -f1)"
cat > "$STAGE/DEBIAN/control" <<EOF
Package: grabpool
Version: $VERSION
Section: net
Priority: optional
Architecture: all
Depends: python3 (>= 3.11)
Recommends: aria2, ffmpeg, xdg-utils
Installed-Size: $TAILLE
Maintainer: David HARPUTOGLU (aidé par IA) <kasparof57@gmail.com>
Homepage: https://github.com/davidharputoglu/grabpool
Description: Téléchargeur libre : vidéos, musiques, galeries et fichiers directs
 Grabpool est un téléchargeur local, sans compte et sans télémétrie.
 Il utilise yt-dlp, gallery-dl, aria2c et ffmpeg, et propose une
 interface web locale ainsi qu'une ligne de commande.
EOF

mkdir -p "$SORTIE"
dpkg-deb --root-owner-group --build "$STAGE" "$SORTIE/grabpool_${VERSION}_all.deb"
echo "Paquet créé : $SORTIE/grabpool_${VERSION}_all.deb"
