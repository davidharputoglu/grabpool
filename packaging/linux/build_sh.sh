#!/usr/bin/env bash
# Construit l'installateur autonome .sh (application + dépendances Python incluses).
# Usage : packaging/linux/build_sh.sh [DOSSIER_SORTIE]
set -euo pipefail

RACINE="$(cd "$(dirname "$0")/../.." && pwd)"
VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' "$RACINE/pyproject.toml" | head -1)"
SORTIE="${1:-$RACINE/dist/linux}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

STAGE="$TMP/stage"
bash "$RACINE/packaging/linux/preparer_stage.sh" "$STAGE"

PAYLOAD="$TMP/payload"
mkdir -p "$PAYLOAD"
cp -r "$STAGE/opt/grabpool/app" "$STAGE/opt/grabpool/vendor" "$PAYLOAD/"
cp "$RACINE/assets/logo/logo-256.png" "$PAYLOAD/grabpool.png"
tar -czf "$TMP/payload.tar.gz" -C "$PAYLOAD" app vendor grabpool.png

HEADER="$RACINE/packaging/linux/installer-header.sh"
LIGNE=$(( $(wc -l < "$HEADER") + 1 ))
mkdir -p "$SORTIE"
sed "s/@LIGNE_PAYLOAD@/$LIGNE/" "$HEADER" > "$SORTIE/grabpool-${VERSION}-install.sh"
cat "$TMP/payload.tar.gz" >> "$SORTIE/grabpool-${VERSION}-install.sh"
chmod +x "$SORTIE/grabpool-${VERSION}-install.sh"
echo "Installateur créé : $SORTIE/grabpool-${VERSION}-install.sh"
