# Grabpool 0.1

Téléchargeur libre, simple et multiplateforme : vidéos, musiques, galeries d'images et fichiers directs. Il fonctionne sous **Windows** et sous **Linux**.

**Créateur :** David HARPUTOGLU (aidé par IA) — [kasparof57@gmail.com](mailto:kasparof57@gmail.com)

Grabpool fonctionne sur votre ordinateur, sans compte, sans publicité et sans télémétrie. Il réutilise les outils libres `yt-dlp`, `gallery-dl`, `aria2c` et `ffmpeg`.

## Licence

Grabpool est distribué sous **licence MIT** (voir le fichier `LICENSE`).

Pourquoi la MIT : c'est une licence libre et gratuite, courte et très répandue. Elle autorise l'utilisation, la modification et la redistribution, y compris commerciale, à condition de garder le nom de l'auteur et le texte de la licence. Le logiciel reste fourni sans garantie. Si vous préférez qu'une version modifiée doive rester libre et gratuite, la licence **GNU GPL v3** est l'autre bon choix.

Les outils tiers (`yt-dlp`, `gallery-dl`, `aria2c`, `ffmpeg`) sont installés séparément et restent soumis à leurs propres licences.

## Avertissement

Grabpool est un outil technique de téléchargement. Il n'héberge, ne stocke et ne distribue aucun contenu : il récupère uniquement les fichiers accessibles aux liens que vous fournissez, à votre demande.

Utilisez Grabpool seulement pour des contenus que vous êtes autorisé à télécharger : contenus du domaine public, sous licence libre, ou pour lesquels vous disposez de l'accord du titulaire des droits. Télécharger une œuvre protégée sans autorisation peut enfreindre le droit d'auteur et les conditions d'utilisation des sites concernés. Grabpool ne contourne aucun dispositif de protection (DRM) et ne prend pas en charge les torrents et liens magnet dans la version 0.1. Vous restez seul responsable de l'usage que vous faites du logiciel et des contenus téléchargés.

Le logiciel est fourni « en l'état », sans garantie expresse ou implicite. L'auteur ne peut être tenu responsable des dommages directs ou indirects liés à son utilisation. En utilisant Grabpool, vous acceptez l'ensemble de ces conditions.

## Prérequis

- Python 3.11 ou plus récent (Windows ou Linux).
- `aria2c` et `ffmpeg` accessibles dans le `PATH`, placés dans `tools/<plateforme>/`, ou indiqués par les variables `GRABPOOL_ARIA2C` et `GRABPOOL_FFMPEG`.
- `yt-dlp` et `gallery-dl` sont installés avec Grabpool (dépendances Python) ; ils peuvent aussi être remplacés par `GRABPOOL_YTDLP` et `GRABPOOL_GALLERY_DL`.

Le dossier `tools/<plateforme>/` dépend du système : `tools/windows-x64/` sous Windows, `tools/linux-x64/` sous Linux (ou `windows-arm64`, `linux-arm64` selon la machine). Les binaires placés dans `tools/` sont trouvés automatiquement.

### Installer `aria2c` et `ffmpeg`

Sous Windows : téléchargez `aria2c.exe` et `ffmpeg.exe` depuis leurs sites officiels, puis ajoutez leur dossier au `PATH` ou copiez-les dans `tools/windows-x64/`.

Sous Linux (Debian, Ubuntu et dérivés) :

```bash
sudo apt install aria2 ffmpeg
```

Sous Fedora :

```bash
sudo dnf install aria2 ffmpeg
```

## Installation

Sous Windows (PowerShell ou Git Bash) :

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

Sous Linux :

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
```

### Avec pip (Python 3.11 ou plus récent)

Grabpool n'est pas publié sur PyPI : pip l'installe depuis le dossier des sources. Un environnement virtuel est recommandé, car le module s'appelle `app`, un nom courant.

Sous Linux :

```bash
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/grabpool --version
```

Sous Windows (PowerShell) :

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install .
.venv\Scripts\grabpool.exe --version
```

pip installe aussi `yt-dlp` et `gallery-dl`. La commande `grabpool` remplace alors `python -m app` (par exemple `grabpool web` ou `grabpool add LIEN`).

## Installation personnalisée et paquets

### Windows

- **Installateur** `dist/windows/Grabpool-0.1-installer.exe` (Inno Setup) : choix de la langue de l'interface (français, anglais, espagnol, italien, portugais, arabe, turc), du dossier d'installation et des raccourcis. La langue choisie est écrite dans `%USERPROFILE%\.grabpool\config.json`.
- **Version portable** `dist/windows/Grabpool-0.1-portable.exe` : aucun réglage n'est écrit en dehors du dossier de données.

### JAR (Windows, Linux, macOS)

Le fichier `dist/grabpool-0.1.jar` contient l'application. Il demande Python 3.11 ou plus récent et installe `yt-dlp` et `gallery-dl` dans le dossier choisi au premier lancement.

```bash
# Installation sur cette machine (lanceur + dossier dédié)
java -jar grabpool-0.1.jar install --dir "C:\Grabpool" --lang fr

# Version portable (dossier autonome, lancée immédiatement)
java -jar grabpool-0.1.jar portable --dir "D:\Grabpool-portable" --lang en

# Sans argument : question interactive (mode, dossier, langue)
java -jar grabpool-0.1.jar
```

- Mode **installation** : dossier par défaut `%LOCALAPPDATA%\Grabpool` sous Windows, `~/.local/share/grabpool` ailleurs ; crée le lanceur `grabpool.cmd` (Windows) ou `grabpool` (Linux/macOS).
- Mode **portable** : dossier par défaut `./Grabpool-portable` ; tout (application, outils, données, JAR) reste dans ce dossier.
- `--lang` accepte : `fr, en, es, it, pt, ar, tr, az, tk, uz, kk, ky, tt, ba, cv, sah, ug, kaa, gag, crh`.
- `--no-run` prépare le dossier sans lancer l'application.

### Linux

Paquets construits dans `dist/linux/` : `.deb` (Debian, Ubuntu, Raspberry Pi OS), `.rpm` (Fedora, openSUSE), `.AppImage`, installateur `.sh` et archives source.

```bash
# Installateur autonome : dossier, lanceur, langue, raccourci menu
sh grabpool-0.1-install.sh --dir ~/logiciels/grabpool --bin ~/.local/bin --lang es
sh grabpool-0.1-install.sh --uninstall
```

### Docker et dérivés (Portainer, Podman, Dockge…)

Voir `packaging/docker/README.md`. Le nom de domaine local (exemple `popo.com`) s'ajoute avec `packaging/docker/hosts-ajouter.ps1` (Windows) ou `packaging/docker/hosts-ajouter.sh` (Linux/macOS), puis `docker compose -f packaging/docker/docker-compose-domaine.yml up -d --build` et `http://popo.com/`.

## Langues de l'interface

L'interface est disponible en **français**, **anglais**, **espagnol**, **italien**, **portugais**, **arabe** (écriture de droite à gauche) et dans les langues turciques : turc, azéri, turkmène, ouzbek, kazakh, kirghiz, tatar, bachkir, tchouvache, sakha, ouïghour (droite à gauche), karakalpak, gagaouze et tatar de Crimée. La langue se choisit dans **Réglages → Langue de l'interface** (ou `python -m app config --language tr`) et est enregistrée dans `config.json`.

## Lancer l'interface web

Sous Windows :

```powershell
.venv\Scripts\python.exe -m app web
```

Sous Linux :

```bash
.venv/bin/python -m app web
```

L'interface s'ouvre dans le navigateur sur `http://127.0.0.1:8765/`. Options utiles :

```bash
# Windows
.venv\Scripts\python.exe -m app web --port 9000 --no-open
.venv\Scripts\python.exe -m app --data-dir D:\Grabpool web

# Linux
.venv/bin/python -m app web --port 9000 --no-open
.venv/bin/python -m app --data-dir ~/grabpool web
```

L'interface comprend :

- **File d'attente** : ajout de plusieurs liens, type automatique ou manuel, qualité, format audio, groupe (playlist/chaîne), archive `.cbz`, dossier de destination, statistiques, pauses et reprises, activité du moteur.
- **Historique** : travaux terminés, annulés ou en erreur, fichiers produits, dossier de sortie, essai à nouveau, retrait de la liste sans effacer les fichiers.
- **Réglages** : dossier de téléchargement, nombre de téléchargements en parallèle, traitement automatique, réduction des animations, thèmes, licence et avertissement.

Le dossier de données par défaut est `~/.grabpool` (ou la valeur de `GRABPOOL_DATA_DIR`). Il contient `grabpool.db`, `config.json` et `downloads/`.

### Thèmes

Neuf thèmes sont disponibles dans l'interface, appliqués immédiatement et mémorisés dans le navigateur :

- **Turquoise** (thème principal)
- **Aigue-marine**
- **Océan**
- **Améthyste**
- **Émeraude**
- **Ambre**
- **Rose**
- **Sombre**
- **Noir** (noir absolu pour écrans OLED)

## Lancer le moteur en ligne de commande

Les commandes acceptent l'option globale `--data-dir DOSSIER` (avant ou après la sous-commande). Remplacez `.venv\Scripts\python.exe` par `.venv/bin/python` sous Linux.

```bash
# Ajouter des liens (type détecté automatiquement)
python -m app add "https://example.com/video.mp4" "https://example.com/galerie.html" "https://example.com/fichier.bin"

# Options : --type auto|video|music|images|file, --quality best|1080p|720p|audio,
# --audio-format mp3|m4a|opus, --group / --no-group, --cbz / --no-cbz, --dir DOSSIER

# Traiter la file (Ctrl+C met les téléchargements en pause)
python -m app run

# Voir la file et l'historique
python -m app status
python -m app history

# Agir sur un travail (ID) ou sur toute la file (all)
python -m app pause 1
python -m app resume 1
python -m app cancel 1
python -m app retry 1
python -m app remove 1

# Configuration
python -m app config
python -m app config --download-dir /chemin/vers/Telechargements --max-parallel 3
python -m app config --language tr

# Version
python -m app --version
```

Le moteur traite les fichiers dans `tmp/job-<id>` puis déplace les fichiers finis vers la destination. Les travaux en pause ou interrompus reprennent avec les outils (`aria2c --continue`, reprise `.part`, reprise yt-dlp). Un seul moteur `run` (ou `web`) utilise un dossier de données à la fois.

Galerie d'images : par défaut, les images sont conservées et une archive `.cbz` est créée avec les pages numérotées dans l'ordre naturel (`001.png`, `002.png`…). Utilisez `--no-cbz` pour ne pas créer l'archive.

## Tests

Sous Windows :

```powershell
.venv\Scripts\python.exe -m pytest -q
```

Sous Linux :

```bash
.venv/bin/python -m pytest -q
```

La suite couvre la détection des liens, la configuration, la base SQLite, les outils communs, les téléchargeurs vidéo/musique, images et fichiers, la file d'attente, la ligne de commande, le serveur web local et l'API JSON.

Le test d'intégration clé (`tests/test_integration_resume.py`) utilise un serveur HTTP local, les vrais `yt-dlp`, `gallery-dl`, `aria2c` et `ffmpeg` :

1. il ajoute trois liens de types différents (vidéo, galerie d'images avec `.cbz`, fichier direct) ;
2. il coupe la connexion en plein téléchargement (vidéo, fichier, page de galerie et image) ;
3. il vérifie que les trois travaux se terminent, que la reprise utilise l'en-tête HTTP `Range`, que l'archive `.cbz` respecte l'ordre des pages et que le fichier direct est identique à l'original (SHA-256).

Si `ffmpeg` n'est pas dans le `PATH`, l'extra de développement `imageio-ffmpeg` fournit un binaire pour les tests, ou indiquez `GRABPOOL_TEST_FFMPEG`.

## Structure

```
app/
  cli.py            ligne de commande
  web.py            serveur web local et API JSON
  queue.py          file d'attente, verrou moteur, reprise après redémarrage
  db.py             base SQLite
  detect.py         détection des types de liens
  config.py         configuration
  downloaders/      yt-dlp (vidéo/musique), gallery-dl (images + .cbz), aria2c (fichiers)
  static/           interface web (HTML, CSS, JavaScript, logo)
assets/logo/        logo source
tests/              tests unitaires et tests d'intégration
```
