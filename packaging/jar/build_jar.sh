#!/usr/bin/env bash
# Construit le lanceur Java portable dist/grabpool-<version>.jar.
# Prérequis : JDK 8 ou plus récent (javac, jar). Le lanceur est compilé pour Java 8.
# Fonctionne sous Windows (Git Bash) et Linux.
set -euo pipefail

RACINE="$(cd "$(dirname "$0")/../.." && pwd)"
VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' "$RACINE/pyproject.toml" | head -1)"
SORTIE="${1:-$RACINE/dist}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

mkdir -p "$TMP/classes" "$SORTIE"
javac --release 8 -encoding UTF-8 -d "$TMP/classes" "$RACINE/packaging/jar/GrabpoolLauncher.java"

cp -r "$RACINE/app" "$TMP/app"
find "$TMP/app" -name '__pycache__' -type d -prune -exec rm -rf {} +
find "$TMP/app" -name '*.pyc' -delete

jar --create --file "$SORTIE/grabpool-$VERSION.jar" --main-class GrabpoolLauncher \
    -C "$TMP/classes" . -C "$TMP" app

echo "JAR créé : $SORTIE/grabpool-$VERSION.jar"
