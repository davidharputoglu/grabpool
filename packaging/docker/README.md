# Grabpool avec Docker

L'image contient l'application, l'interface web, `yt-dlp`, `gallery-dl`, `aria2c` et `ffmpeg`. Elle fonctionne sur `linux/amd64`, `linux/arm64` et `linux/arm/v7` (Raspberry Pi 3 et plus).

## Démarrage rapide

Depuis la racine du dépôt :

```bash
docker compose up -d --build
```

Ouvrez ensuite `http://127.0.0.1:8765/`.

Ou sans Compose :

```bash
docker build -f packaging/docker/Dockerfile -t grabpool:0.1 .
docker run -d --name grabpool --restart unless-stopped \
  -p 127.0.0.1:8765:8765 \
  -v grabpool-data:/data \
  grabpool:0.1
```

Le volume `/data` contient `grabpool.db`, `config.json` et `downloads/`. Pour récupérer les fichiers sur l'hôte, remplacez le volume par un dossier :

```bash
-v /srv/grabpool:/data
```

## Nom de domaine local (exemple : popo.com)

Pour ouvrir Grabpool avec un nom choisi au lieu de `http://127.0.0.1:8765/` :

1. Ajoutez le nom au fichier `hosts` de la machine (une seule fois) :
   - **Windows** (PowerShell en administrateur) :
     ```powershell
     powershell -ExecutionPolicy Bypass -File packaging\docker\hosts-ajouter.ps1 -Domaine popo.com
     ```
   - **Linux / macOS** :
     ```bash
     sudo sh packaging/docker/hosts-ajouter.sh popo.com
     ```
   - **Portainer / Docker sur une autre machine** : ajoutez `127.0.0.1 popo.com` dans le fichier `hosts` de l'ordinateur qui ouvre le navigateur.
2. Publiez le port 80 de la machine vers le port 8765 du conteneur :
   ```bash
   docker compose -f packaging/docker/docker-compose-domaine.yml up -d --build
   ```
   Le fichier `docker-compose-domaine.yml` contient déjà `127.0.0.1:80:8765`. Si le port 80 est pris, utilisez par exemple `127.0.0.1:8080:8765` et ouvrez `http://popo.com:8080/`.
3. Ouvrez `http://popo.com/` dans le navigateur.

Pour retirer l'entrée : ajoutez `--retirer` au script (`-Retirer` sous PowerShell).

Dans Portainer, remplacez la ligne des ports de la pile par `"127.0.0.1:80:8765"` (ou `"80:8765"` pour un accès depuis le réseau local).

## Portainer

- **Pile (Stack) → Repository** : pointez vers le dépôt GitHub et choisissez `docker-compose.yml` (racine) ou `packaging/docker/portainer-stack.yml`. Portainer construit l'image depuis les sources.
- **Pile (Stack) → Web editor** : collez le contenu de `packaging/docker/portainer-stack.yml` après avoir publié l'image dans un registre (voir ci-dessous).
- **Modèle d'application** : ajoutez `packaging/docker/portainer-template.json` dans *Settings → App Templates* (URL ou fichier local).

## Autres dérivés (Podman, Dockge, Yacht, Komodo…)

Le fichier `docker-compose.yml` est compatible avec Podman Compose, Dockge, Yacht et les autres interfaces qui lisent les fichiers Compose. Avec Podman :

```bash
podman build -f packaging/docker/Dockerfile -t grabpool:0.1 .
podman run -d --name grabpool -p 127.0.0.1:8765:8765 -v grabpool-data:/data grabpool:0.1
```

## Construire et publier une image multi-architecture

```bash
docker buildx build \
  --platform linux/amd64,linux/arm64,linux/arm/v7 \
  -f packaging/docker/Dockerfile \
  -t ghcr.io/davidharputoglu/grabpool:0.1 \
  --push .
```

## Raspberry Pi 3

- Raspberry Pi OS Bookworm (32 bits `armhf` ou 64 bits `arm64`) convient.
- L'image `linux/arm/v7` fonctionne sur Raspberry Pi 3 en 32 bits ; `linux/arm64` sur Raspberry Pi OS 64 bits.
- Le port 8765 n'est publié que sur `127.0.0.1` par défaut. Pour y accéder depuis un autre appareil du réseau local, remplacez la ligne des ports par `"8765:8765"` et protégez l'accès (l'interface n'a pas de mot de passe).

## Sécurité

L'interface n'a pas d'authentification : gardez le port sur `127.0.0.1` ou placez un reverse proxy protégé devant si vous l'exposez. Le conteneur tourne avec un utilisateur non privilégié (`grabpool`, uid 1000).
