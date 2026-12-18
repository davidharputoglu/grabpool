#!/usr/bin/env bash
# Construit le paquet RPM (Fedora, openSUSE, RHEL, Mageia…) avec nfpm.
# nfpm est téléchargé automatiquement dans packaging/linux/.tools/ s'il manque.
# Usage : packaging/linux/build_rpm.sh [DOSSIER_SORTIE]
set -euo pipefail

RACINE="$(cd "$(dirname "$0")/../.." && pwd)"
VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' "$RACINE/pyproject.toml" | head -1)"
SORTIE="${1:-$RACINE/dist/linux}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

STAGE="$TMP/stage"
bash "$RACINE/packaging/linux/preparer_stage.sh" "$STAGE"
rm -f "$STAGE/.grabpool-version"

TOOLS="$RACINE/packaging/linux/.tools"
NFPM="${NFPM:-$TOOLS/nfpm}"
if [ ! -x "$NFPM" ]; then
    mkdir -p "$TOOLS"
    case "$(uname -m)" in
        x86_64|amd64) NFPM_ARCH="x86_64" ;;
        aarch64|arm64) NFPM_ARCH="arm64" ;;
        armv7l|armv6l) NFPM_ARCH="armv7" ;;
        *) echo "Architecture non prise en charge pour nfpm : $(uname -m)" >&2; exit 1 ;;
    esac
    URL="$(curl -fsSL https://api.github.com/repos/goreleaser/nfpm/releases/latest \
        | grep -o "https://[^\"]*nfpm_[^\"]*Linux_${NFPM_ARCH}\.tar\.gz" | head -1)"
    if [ -z "$URL" ]; then
        echo "Téléchargement de nfpm impossible (réseau ou version introuvable)." >&2
        exit 1
    fi
    curl -fsSL "$URL" | tar -xz -C "$TOOLS" nfpm
fi

mkdir -p "$SORTIE"
# nfpm ne développe pas toujours ${STAGE} : on remplace les variables nous-mêmes.
CONFIG="$TMP/nfpm.yaml"
sed -e "s|\${VERSION}|$VERSION|g" -e "s|\${STAGE}|$STAGE|g" "$RACINE/packaging/linux/nfpm.yaml" > "$CONFIG"
VERSION="$VERSION" STAGE="$STAGE" "$NFPM" package \
    --config "$CONFIG" \
    --packager rpm \
    --target "$SORTIE/grabpool-${VERSION}-1.noarch.rpm"
echo "Paquet créé : $SORTIE/grabpool-${VERSION}-1.noarch.rpm"
