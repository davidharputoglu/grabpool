"""Téléchargement de galeries d'images avec gallery-dl, puis création d'un .cbz."""

from __future__ import annotations

import os
import re
import zipfile
from pathlib import Path

from ..db import Job
from ..errors import DownloadError, DownloadStopped
from .common import ToolResolver, failure_message, is_temp_file, run_process

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".avif", ".heic"}
_INVALID_NAME_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def natural_key(value: str) -> list[tuple[int, object]]:
    """Clé de tri naturel : page 2 avant page 10."""
    morceaux = re.split(r"(\d+)", value.casefold())
    cle: list[tuple[int, object]] = []
    for morceau in morceaux:
        if not morceau:
            continue
        if morceau.isdigit():
            cle.append((0, int(morceau)))
        else:
            cle.append((1, morceau))
    return cle


def sanitize_stem(name: str, fallback: str = "gallery") -> str:
    """Nettoie un nom de fichier sans extension pour Windows, Linux et macOS."""
    propre = _INVALID_NAME_RE.sub("_", (name or "").strip()).strip(" .")
    propre = propre[:120].rstrip(" .")
    return propre or fallback


def find_images(work_dir: Path) -> list[Path]:
    """Retourne les images du dossier de travail, dans l'ordre naturel des pages."""
    work_dir = Path(work_dir).resolve()
    images = [
        chemin
        for chemin in work_dir.rglob("*")
        if chemin.is_file()
        and chemin.suffix.lower() in IMAGE_EXTS
        and not is_temp_file(chemin)
        and not chemin.name.startswith(".")
    ]
    images.sort(key=lambda chemin: natural_key(chemin.relative_to(work_dir).as_posix()))
    return images


def create_cbz(work_dir: Path, default_name: str = "gallery") -> Path:
    """Crée une archive .cbz (ZIP) avec les pages numérotées dans l'ordre.

    L'archive est placée à côté du dossier commun des images. Si plusieurs
    dossiers sont mélangés, elle est placée à la racine du dossier de travail.
    """
    work_dir = Path(work_dir).resolve()
    images = find_images(work_dir)
    if not images:
        raise DownloadError("Aucune image trouvée pour créer l'archive .cbz.")

    commun = Path(os.path.commonpath([str(image.parent) for image in images])).resolve()
    try:
        commun.relative_to(work_dir)
    except ValueError:
        commun = work_dir

    if commun == work_dir:
        nom = sanitize_stem(default_name)
        dossier_archive = work_dir
    else:
        nom = sanitize_stem(commun.name)
        dossier_archive = commun.parent

    archive = dossier_archive / f"{nom}.cbz"
    temporaire = archive.with_name(archive.name + ".tmp")
    largeur = max(3, len(str(len(images))))

    try:
        with zipfile.ZipFile(temporaire, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for numero, image in enumerate(images, start=1):
                zf.write(image, arcname=f"{numero:0{largeur}d}{image.suffix.lower()}")
        os.replace(temporaire, archive)
    finally:
        if temporaire.exists():
            temporaire.unlink(missing_ok=True)
    return archive


def build_command(job: Job, work_dir: Path, gallery_dl: list[str]) -> list[str]:
    """Construit la commande gallery-dl (sans couleurs, avec 4 essais)."""
    return [
        *gallery_dl,
        "--destination",
        str(work_dir),
        "--no-colors",
        "--retries",
        "4",
        "--sleep-retries",
        "1",
        "--",
        job.url,
    ]


def _has_files(work_dir: Path) -> bool:
    return any(
        chemin.is_file() and not is_temp_file(chemin)
        for chemin in work_dir.rglob("*")
    )


def download(
    job: Job,
    work_dir: Path,
    tools: ToolResolver,
    should_stop,
    on_progress,
) -> None:
    """Télécharge la galerie, puis crée le .cbz si l'option est activée."""
    work_dir.mkdir(parents=True, exist_ok=True)
    commande = build_command(job, work_dir, tools.resolve("gallery-dl"))
    resultat = run_process(
        commande,
        cwd=work_dir,
        should_stop=should_stop,
    )
    if resultat.stopped:
        raise DownloadStopped()
    if resultat.returncode != 0:
        raise DownloadError(failure_message("gallery-dl a échoué", resultat))
    if not _has_files(work_dir):
        raise DownloadError("gallery-dl n'a téléchargé aucun fichier. Vérifiez le lien ou les droits d'accès.")

    # Galerie sans image (par exemple une vidéo) : le .cbz n'a pas de sens.
    if job.make_cbz and find_images(work_dir):
        create_cbz(work_dir, default_name="gallery")
    on_progress(100.0)
