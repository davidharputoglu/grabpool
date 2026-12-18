"""Tests d'intégration avec les vrais yt-dlp, gallery-dl, aria2c et ffmpeg.

Un serveur HTTP local fournit une vidéo, une galerie d'images et un fichier
direct. Il peut couper les connexions pour vérifier la reprise.
"""

from __future__ import annotations

import hashlib
import sys
import zipfile
from pathlib import Path

import pytest

from app.config import Config
from app.downloaders.common import ToolResolver
from app.queue import DownloadQueue


def _sha256(chemin: Path) -> str:
    return hashlib.sha256(chemin.read_bytes()).hexdigest()


def _outils_avec_galerie_locale(tmp_path: Path, tools: ToolResolver) -> ToolResolver:
    """Lance le vrai gallery-dl avec l'extracteur générique adapté à un port local.

    L'extracteur générique officiel ignore le numéro de port dans l'URL. Le
    script de test corrige uniquement cette expression régulière avant de
    lancer le vrai gallery-dl : le téléchargement, les essais et la reprise
    restent ceux de l'outil réel.
    """
    enveloppe = tmp_path / "lancer_gallery_dl.py"
    enveloppe.write_text(
        "import gallery_dl\n"
        "from gallery_dl.extractor import generic\n"
        "generic.GenericExtractor.pattern = (\n"
        "    r'(?i)(?P<generic>g(?:eneric)?:)?'\n"
        "    r'(?P<scheme>https?://)?'\n"
        "    r'(?P<domain>[-\\w\\.]+(?::\\d+)?)'\n"
        "    r'(?P<path>/[^?#]*)?'\n"
        "    r'(?:\\?(?P<query>[^#]*))?'\n"
        "    r'(?:\\#(?P<fragment>.*))?'\n"
        ")\n"
        "raise SystemExit(gallery_dl.main())\n",
        encoding="utf-8",
    )
    return ToolResolver(
        tools.data_dir,
        overrides={"gallery-dl": [sys.executable, str(enveloppe)]},
    )


def _creer_service(tmp_path: Path, real_tools: ToolResolver, base: str) -> DownloadQueue:
    return DownloadQueue(
        tmp_path / "data",
        config=Config(download_dir=tmp_path / "out", max_parallel=3),
        tools=_outils_avec_galerie_locale(tmp_path, real_tools),
    )


def _verifier_resultats(tmp_path: Path, serveur, service: DownloadQueue, jobs) -> None:
    sortie = tmp_path / "out"
    fichiers = sorted(p.relative_to(sortie).as_posix() for p in sortie.rglob("*") if p.is_file())
    assert any(p.endswith(".mp4") for p in fichiers), fichiers
    archives = [p for p in sortie.rglob("*.cbz")]
    assert len(archives) == 1, fichiers
    with zipfile.ZipFile(archives[0]) as zf:
        assert zf.namelist() == ["001.png", "002.png", "003.png", "004.png"]
        # Ordre naturel : page_1, page_2, page_3, page_10.
        for nom_archive, page in zip(
            zf.namelist(), ("page_1.png", "page_2.png", "page_3.png", "page_10.png")
        ):
            assert zf.read(nom_archive) == (serveur.root / "pages" / page).read_bytes()
    assert _sha256(sortie / "sample.bin") == _sha256(serveur.root / "sample.bin")
    for job in jobs:
        frais = service.db.get_job(job.id)
        assert frais is not None and frais.status == "completed", (
            f"#{job.id} {frais.status if frais else '?'} : {frais.error if frais else ''}"
            f"\nRequêtes : {serveur.requests}"
        )
        assert frais.progress == pytest.approx(100.0)


def test_trois_types_reels_sans_coupure(tmp_path: Path, http_server, real_tools: ToolResolver) -> None:
    serveur, base = http_server
    service = _creer_service(tmp_path, real_tools, base)
    jobs = [
        service.add(f"{base}/video.mp4"),
        service.add(f"{base}/gallery.html", kind="images"),
        service.add(f"{base}/sample.bin", kind="file"),
    ]

    resume = service.run(max_parallel=3)
    assert (resume.completed, resume.errors) == (3, 0)
    _verifier_resultats(tmp_path, serveur, service, jobs)


def test_trois_types_coupure_reseau_et_reprise(
    tmp_path: Path, http_server, real_tools: ToolResolver
) -> None:
    serveur, base = http_server
    # Le réseau est coupé en plein téléchargement de chaque média :
    # - vidéo : la 1re requête sert à l'extraction, la 2e au fichier ;
    # - fichier direct : dès la 1re requête ;
    # - galerie : page HTML puis une image.
    serveur.cut_on_request["/video.mp4"] = (2, 40_000)
    serveur.cut_on_request["/sample.bin"] = (1, 500_000)
    serveur.cut_on_request["/gallery.html"] = (1, 40)
    serveur.cut_on_request["/pages/page_2.png"] = (1, 30)

    service = _creer_service(tmp_path, real_tools, base)
    jobs = [
        service.add(f"{base}/video.mp4"),
        service.add(f"{base}/gallery.html", kind="images"),
        service.add(f"{base}/sample.bin", kind="file"),
    ]

    evenements: list[str] = []
    resume = service.run(max_parallel=3, on_event=evenements.append)
    assert (resume.completed, resume.errors) == (3, 0), (
        f"Événements : {evenements}\nRequêtes : {serveur.requests}"
    )
    _verifier_resultats(tmp_path, serveur, service, jobs)

    # La reprise après coupure doit utiliser l'en-tête Range.
    reprises = [
        r for r in serveur.requests
        if r.range_header and r.status == 206 and r.bytes_sent > 0
    ]
    chemins = {r.path for r in reprises}
    assert "/video.mp4" in chemins, serveur.requests
    assert "/sample.bin" in chemins, serveur.requests
    assert "/pages/page_2.png" in chemins, serveur.requests
    # La page HTML coupée a dû être redemandée après la coupure.
    demandes_galerie = [r for r in serveur.requests if r.path == "/gallery.html"]
    assert len(demandes_galerie) >= 2, serveur.requests
    assert any(r.bytes_sent == 40 for r in demandes_galerie), serveur.requests
