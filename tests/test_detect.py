"""Tests de la détection automatique du type de lien."""

from __future__ import annotations

import pytest

from app.detect import (
    detect_kind,
    normalize_url,
    resolve_kind,
    validate_audio_format,
    validate_quality,
)
from app.errors import LinkError, UnsupportedLink


@pytest.mark.parametrize(
    ("url", "attendu"),
    [
        ("https://www.youtube.com/watch?v=abc123", "video"),
        ("https://youtu.be/abc123", "video"),
        ("https://www.youtube.com/playlist?list=PL123", "video"),
        ("https://soundcloud.com/artiste/titre", "music"),
        ("https://artiste.bandcamp.com/album/test", "music"),
        ("https://www.pixiv.net/artworks/123", "images"),
        ("https://www.deviantart.com/a/b", "images"),
        ("https://cdn.example.com/photo.JPG?taille=grande", "images"),
        ("https://cdn.example.com/clip.mp4", "video"),
        ("https://cdn.example.com/archive.zip", "file"),
        ("https://cdn.example.com/document.pdf", "file"),
        ("https://example.com/", "file"),
    ],
)
def test_detect_kind(url: str, attendu: str) -> None:
    assert detect_kind(url) == attendu


def test_audio_direct_reste_un_fichier() -> None:
    """Un .mp3 direct est déjà un fichier : pas besoin d'extraction audio."""
    assert detect_kind("https://cdn.example.com/musique.mp3") == "file"
    assert detect_kind("https://cdn.example.com/musique.opus?dl=1") == "file"


def test_normalize_url_enleve_les_espaces() -> None:
    assert normalize_url("  https://example.com/fichier.bin \n") == "https://example.com/fichier.bin"


@pytest.mark.parametrize("url", ["magnet:?xt=urn:btih:123", "https://example.com/fichier.torrent", "https://example.com/fichier.TORRENT?x=1"])
def test_torrents_refuses(url: str) -> None:
    with pytest.raises(UnsupportedLink, match="torrent"):
        detect_kind(url)


@pytest.mark.parametrize("url", ["", "   ", "ftp://example.com/a.bin", "file:///C:/a.bin", "https://"])
def test_liens_invalides(url: str) -> None:
    with pytest.raises(LinkError):
        detect_kind(url)


def test_resolve_kind_corrige_le_type() -> None:
    url = "https://www.youtube.com/watch?v=abc123"
    assert resolve_kind(url, "auto") == "video"
    assert resolve_kind(url, "music") == "music"
    assert resolve_kind(url, "images") == "images"
    assert resolve_kind(url, "file") == "file"


def test_resolve_kind_refuse_un_type_inconnu() -> None:
    with pytest.raises(LinkError, match="Type inconnu"):
        resolve_kind("https://example.com/a.bin", "torrent")


@pytest.mark.parametrize("qualite", ["best", "1080p", "720p", "audio"])
def test_qualites_valides(qualite: str) -> None:
    assert validate_quality(qualite) == qualite


def test_qualite_invalide() -> None:
    with pytest.raises(LinkError, match="Qualité inconnue"):
        validate_quality("4k")


@pytest.mark.parametrize("format_audio", ["mp3", "m4a", "opus"])
def test_formats_audio_valides(format_audio: str) -> None:
    assert validate_audio_format(format_audio) == format_audio


def test_format_audio_invalide() -> None:
    with pytest.raises(LinkError, match="Format audio inconnu"):
        validate_audio_format("wav")
