#!/usr/bin/env bash
# Prépare l'arborescence Linux commune : application, dépendances Python
# embarquées (yt-dlp, gallery-dl), lanceur, raccourci et icône.
# Usage : preparer_stage.sh DOSSIER_STAGE
set -euo pipefail

RACINE="$(cd "$(dirname "$0")/../.." && pwd)"
VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' "$RACINE/pyproject.toml" | head -1)"
STAGE="${1:?Usage : preparer_stage.sh DOSSIER_STAGE}"
PYTHON="${PYTHON:-python3}"
PIP="${PIP:-$PYTHON -m pip}"

# Si pip manque (machine Linux sans python3-pip ni python3-venv), on l'installe
# dans un dossier temporaire, supprimé à la fin : rien n'est ajouté au système.
PIP_TMP=""
if ! $PIP --version >/dev/null 2>&1; then
    PIP_TMP="$(mktemp -d)"
    trap 'rm -rf "$PIP_TMP"' EXIT
    curl -fsSL https://bootstrap.pypa.io/get-pip.py -o "$PIP_TMP/get-pip.py"
    $PYTHON "$PIP_TMP/get-pip.py" --quiet --prefix "$PIP_TMP/prefix"
    SITE="$(ls -d "$PIP_TMP/prefix/lib"/python*/site-packages | head -1)"
    export PYTHONPATH="$SITE${PYTHONPATH:+:$PYTHONPATH}"
    PIP="$PYTHON -m pip"
fi

rm -rf "$STAGE"
mkdir -p "$STAGE/opt/grabpool" "$STAGE/usr/bin" \
    "$STAGE/usr/share/applications" "$STAGE/usr/share/icons/hicolor/256x256/apps"

cp -r "$RACINE/app" "$STAGE/opt/grabpool/app"
find "$STAGE/opt/grabpool/app" -name '__pycache__' -type d -prune -exec rm -rf {} +
find "$STAGE/opt/grabpool/app" -name '*.pyc' -delete

# Dépendances Python embarquées : paquets purs Python, valables sur toutes les architectures.
$PIP install --quiet --no-compile --disable-pip-version-check --upgrade \
    --target "$STAGE/opt/grabpool/vendor" "yt-dlp>=2025.1.1" "gallery-dl>=1.29"
find "$STAGE/opt/grabpool/vendor" -name '__pycache__' -type d -prune -exec rm -rf {} +
find "$STAGE/opt/grabpool/vendor" -name '*.so' -delete
rm -rf "$STAGE/opt/grabpool/vendor/bin"

install -m 0755 "$RACINE/packaging/linux/grabpool-launcher.sh" "$STAGE/usr/bin/grabpool"
sed -i "s|@GRABPOOL_HOME@|/opt/grabpool|g" "$STAGE/usr/bin/grabpool"
install -m 0644 "$RACINE/packaging/linux/grabpool.desktop" "$STAGE/usr/share/applications/grabpool.desktop"
install -m 0644 "$RACINE/assets/logo/logo-256.png" "$STAGE/usr/share/icons/hicolor/256x256/apps/grabpool.png"
echo "$VERSION" > "$STAGE/.grabpool-version"
