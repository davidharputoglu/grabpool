"""Fixtures communes : médias locaux, serveur HTTP, outils réels."""

from __future__ import annotations

import os
import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.downloaders.common import ToolResolver  # noqa: E402
from app.errors import ToolNotFound  # noqa: E402
from tests.helpers import start_test_server, stop_test_server  # noqa: E402


def _find_ffmpeg() -> str | None:
    force = os.environ.get("GRABPOOL_TEST_FFMPEG")
    if force and Path(force).is_file():
        return force
    try:
        import imageio_ffmpeg

        chemin = imageio_ffmpeg.get_ffmpeg_exe()
        if chemin and Path(chemin).is_file():
            return chemin
    except Exception:
        pass
    return shutil.which("ffmpeg")


@pytest.fixture(scope="session")
def ffmpeg_exe() -> str:
    """ffmpeg pour les tests. imageio-ffmpeg sert seulement au développement."""
    chemin = _find_ffmpeg()
    if not chemin:
        pytest.skip("ffmpeg est absent : installez-le ou installez l'extra dev (imageio-ffmpeg).")
    return chemin


def _write_png(chemin: Path, couleur: tuple[int, int, int], taille: int = 8) -> None:
    """Écrit un petit PNG valide sans dépendance à Pillow."""
    largeur = hauteur = taille
    rangee = b"\x00" + bytes(couleur) * largeur

    def morceau(nom: bytes, donnees: bytes) -> bytes:
        return struct.pack(">I", len(donnees)) + nom + donnees + struct.pack(">I", zlib.crc32(nom + donnees) & 0xFFFFFFFF)

    png = (
        b"\x89PNG\r\n\x1a\n"
        + morceau(b"IHDR", struct.pack(">IIBBBBB", largeur, hauteur, 8, 2, 0, 0, 0))
        + morceau(b"IDAT", zlib.compress(rangee * hauteur))
        + morceau(b"IEND", b"")
    )
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(png)


@pytest.fixture(scope="session")
def media_root(tmp_path_factory: pytest.TempPathFactory, ffmpeg_exe: str) -> Path:
    """Crée une petite vidéo, une galerie d'images et un fichier direct."""
    racine = tmp_path_factory.mktemp("medias")
    video = racine / "video.mp4"
    commande = [
        ffmpeg_exe,
        "-y",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "testsrc=size=320x240:rate=15",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:sample_rate=44100",
        "-t",
        "3",
        "-c:v",
        "mpeg4",
        "-q:v",
        "2",
        "-c:a",
        "aac",
        "-b:a",
        "64k",
        "-shortest",
        str(video),
    ]
    resultat = subprocess.run(commande, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if resultat.returncode != 0 or not video.exists() or video.stat().st_size == 0:
        pytest.skip(f"Impossible de générer la vidéo de test avec ffmpeg : {resultat.stderr[:300]}")

    # Fichier direct déterministe de 2 Mio (assez grand pour plusieurs connexions).
    motif = bytes(range(256)) * 16
    fichier = racine / "sample.bin"
    fichier.write_bytes((motif * (2 * 1024 * 1024 // len(motif) + 1))[: 2 * 1024 * 1024])

    # Galerie HTML générique avec des pages dans un ordre volontairement mêlé.
    pages = [
        ("page_10.png", (200, 30, 30)),
        ("page_2.png", (30, 200, 30)),
        ("page_1.png", (30, 30, 200)),
        ("page_3.png", (200, 200, 30)),
    ]
    for nom, couleur in pages:
        _write_png(racine / "pages" / nom, couleur)
    imgs = "\n".join(f'<img src="pages/{nom}">' for nom, _ in pages)
    (racine / "gallery.html").write_text(
        f"<!doctype html><html><head><title>Galerie de test</title></head><body>{imgs}</body></html>",
        encoding="utf-8",
    )
    return racine


@pytest.fixture
def http_server(media_root: Path):
    """Serveur HTTP local, arrêté à la fin du test."""
    serveur, fil, base = start_test_server(media_root)
    try:
        yield serveur, base
    finally:
        stop_test_server(serveur, fil)


@pytest.fixture
def real_tools(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ffmpeg_exe: str) -> ToolResolver:
    """Résolveur vers les vrais outils, avec ffmpeg fourni par l'environnement de test."""
    for variable in ("GRABPOOL_YTDLP", "GRABPOOL_GALLERY_DL", "GRABPOOL_ARIA2C", "GRABPOOL_FFMPEG"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("GRABPOOL_FFMPEG", ffmpeg_exe)
    outils = ToolResolver(tmp_path)
    for nom in ("yt-dlp", "gallery-dl", "aria2c"):
        try:
            outils.resolve(nom)
        except ToolNotFound as exc:
            pytest.skip(str(exc))
    return outils
