"""Détection automatique du type de lien et validation des options."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import unquote, urlparse

from .errors import LinkError, UnsupportedLink

VALID_KINDS = ("video", "music", "images", "file")
VALID_QUALITIES = ("best", "1080p", "720p", "audio")
VALID_AUDIO_FORMATS = ("mp3", "m4a", "opus")

VIDEO_HOSTS = {
    "youtube.com",
    "youtu.be",
    "vimeo.com",
    "dailymotion.com",
    "twitch.tv",
    "tiktok.com",
    "facebook.com",
    "instagram.com",
    "twitter.com",
    "x.com",
    "reddit.com",
}
MUSIC_HOSTS = {
    "soundcloud.com",
    "bandcamp.com",
    "mixcloud.com",
    "audiomack.com",
}
GALLERY_HOSTS = {
    "pixiv.net",
    "danbooru.donmai.us",
    "gelbooru.com",
    "safebooru.org",
    "deviantart.com",
    "flickr.com",
    "imgur.com",
    "pinterest.com",
    "artstation.com",
    "tumblr.com",
}
VIDEO_EXTS = {".mp4", ".webm", ".mkv", ".mov", ".avi", ".m4v", ".flv", ".ts"}
AUDIO_EXTS = {".mp3", ".m4a", ".opus", ".flac", ".ogg", ".wav", ".aac"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".avif", ".heic"}


def _host_matches(host: str, domain: str) -> bool:
    return host == domain or host.endswith("." + domain)


def normalize_url(url: str) -> str:
    """Nettoie un lien et refuse les schémas non HTTP(S) et les torrents."""
    propre = (url or "").strip()
    if not propre:
        raise LinkError("Le lien est vide.")
    parsed = urlparse(propre)
    if parsed.scheme.lower() == "magnet":
        raise UnsupportedLink("Les torrents et liens magnet ne sont pas pris en charge dans la version 0.1.")
    if parsed.scheme.lower() not in ("http", "https"):
        raise LinkError(f"Lien non pris en charge (HTTP ou HTTPS attendu) : {propre}")
    if not parsed.hostname:
        raise LinkError(f"Lien incomplet, nom de site manquant : {propre}")
    if parsed.path.lower().endswith(".torrent"):
        raise UnsupportedLink("Les fichiers .torrent ne sont pas pris en charge dans la version 0.1.")
    return propre


def detect_kind(url: str) -> str:
    """Devine le type du lien : video, music, images ou file.

    Un fichier audio direct (.mp3, .opus…) reste un « file » : il est déjà
    téléchargé et n'a pas besoin d'être extrait. Pour extraire l'audio d'une
    page vidéo ou musicale, choisir --type music.
    """
    propre = normalize_url(url)
    parsed = urlparse(propre)
    host = (parsed.hostname or "").lower()
    extension = Path(unquote(parsed.path)).suffix.lower()

    if any(_host_matches(host, domaine) for domaine in GALLERY_HOSTS):
        return "images"
    if any(_host_matches(host, domaine) for domaine in MUSIC_HOSTS):
        return "music"
    if any(_host_matches(host, domaine) for domaine in VIDEO_HOSTS):
        return "video"
    if extension in IMAGE_EXTS:
        return "images"
    if extension in VIDEO_EXTS:
        return "video"
    return "file"


def resolve_kind(url: str, requested: str = "auto") -> str:
    """Valide le lien puis retourne le type demandé ou détecté."""
    normalize_url(url)
    if requested in (None, "", "auto"):
        return detect_kind(url)
    if requested not in VALID_KINDS:
        raise LinkError(f"Type inconnu : {requested} (choix : {', '.join(VALID_KINDS)}).")
    return requested


def validate_quality(quality: str) -> str:
    if quality not in VALID_QUALITIES:
        raise LinkError(f"Qualité inconnue : {quality} (choix : {', '.join(VALID_QUALITIES)}).")
    return quality


def validate_audio_format(audio_format: str) -> str:
    if audio_format not in VALID_AUDIO_FORMATS:
        raise LinkError(f"Format audio inconnu : {audio_format} (choix : {', '.join(VALID_AUDIO_FORMATS)}).")
    return audio_format
