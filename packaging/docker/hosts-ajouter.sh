#!/bin/sh
# Ajoute un nom de domaine local (ex. popo.com) au fichier /etc/hosts de Linux ou macOS.
# Usage : sudo sh packaging/docker/hosts-ajouter.sh popo.com
#         sudo sh packaging/docker/hosts-ajouter.sh popo.com --retirer
set -eu

DOMAINE="${1:-}"
ACTION="${2:-ajouter}"
HOSTS="${HOSTS:-/etc/hosts}"

if [ -z "$DOMAINE" ]; then
    echo "Usage : sudo sh $0 DOMAINE [--retirer]" >&2
    echo "Exemple : sudo sh $0 popo.com" >&2
    exit 2
fi

if [ "$ACTION" = "--retirer" ]; then
    if grep -qE "^[[:space:]]*127\.0\.0\.1[[:space:]]+${DOMAINE}[[:space:]]*$" "$HOSTS"; then
        grep -vE "^[[:space:]]*127\.0\.0\.1[[:space:]]+${DOMAINE}[[:space:]]*$" "$HOSTS" > "$HOSTS.tmp"
        cat "$HOSTS.tmp" > "$HOSTS"
        rm -f "$HOSTS.tmp"
        echo "Entrée retirée : 127.0.0.1 $DOMAINE"
    else
        echo "Aucune entrée pour $DOMAINE dans $HOSTS."
    fi
    exit 0
fi

if grep -qE "^[[:space:]]*127\.0\.0\.1[[:space:]]+${DOMAINE}[[:space:]]*$" "$HOSTS"; then
    echo "L'entrée existe déjà : 127.0.0.1 $DOMAINE"
    exit 0
fi

printf '\n127.0.0.1 %s\n' "$DOMAINE" >> "$HOSTS"
echo "Entrée ajoutée : 127.0.0.1 $DOMAINE"
echo "Ouvrez maintenant http://$DOMAINE/ (le conteneur doit publier le port 80)."
