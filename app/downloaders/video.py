"""Téléchargement de vidéos et extraction audio avec yt-dlp."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from ..db import Job
from ..errors import DownloadError, DownloadStopped
from .common import ProgressThrottle, ToolResolver, failure_message, run_process

OUTPUT_TEMPLATE = "%(title).180s [%(id)s].%(ext)s"
VIDEO_FORMATS = {
    "best": "bv*+ba/b",
    "1080p": "bv*[height<=1080]+ba/b[height<=1080]/bv*+ba/b",
    "720p": "bv*[height<=720]+ba/b[height<=720]/bv*+ba/b",
}
_ITEM_RE = re.compile(r"\[download\]\s+Downloading item\s+(\d+)\s+of\s+(\d+)")
_PERCENT_RE = re.compile(r"\[download\]\s+(\d+(?:\.\d+)?)%")


def uses_audio_extraction(job: Job) -> bool:
    """Vrai si le travail doit produire un fichier audio seul."""
    return job.kind == "music" or job.quality == "audio"


def is_group_url(url: str) -> bool:
    """Repère une URL de playlist ou de chaîne sans vidéo unique."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host not in ("youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"):
        return False
    if host == "youtu.be":
        # Les liens courts désignent toujours une vidéo unique.
        return False
    chemin = parsed.path.lower()
    if chemin.startswith(("/playlist", "/channel/", "/c/", "/user/", "/@")):
        return True
    requete = parse_qs(parsed.query)
    return "list" in requete and "v" not in requete


def build_command(job: Job, work_dir: Path, ytdlp: list[str], ffmpeg: list[str]) -> list[str]:
    """Construit la commande yt-dlp pour un travail donné."""
    audio = uses_audio_extraction(job)
    commande = [
        *ytdlp,
        "--newline",
        "--no-colors",
        "--paths",
        str(work_dir),
        "--output",
        OUTPUT_TEMPLATE,
        "--ffmpeg-location",
        str(ffmpeg[0]),
        "--retries",
        "5",
        "--fragment-retries",
        "5",
        "--extractor-retries",
        "2",
        "--retry-sleep",
        "1",
    ]
    if audio:
        commande += [
            "--extract-audio",
            "--audio-format",
            job.audio_format,
            "--audio-quality",
            "0",
        ]
    else:
        commande += ["--format", VIDEO_FORMATS[job.quality], "--merge-output-format", "mp4"]

    if job.group_requested:
        commande.append("--yes-playlist")
    else:
        commande.append("--no-playlist")
        if is_group_url(job.url):
            # Une playlist ou une chaîne sans identifiant de vidéo : on prend le premier élément.
            commande += ["--playlist-items", "1"]

    commande += ["--", job.url]
    return commande


class _ProgressState:
    """Suit l'élément courant d'une playlist pour une progression globale."""

    def __init__(self) -> None:
        self.item = 1
        self.total = 1

    def update(self, ligne: str) -> float | None:
        element = _ITEM_RE.search(ligne)
        if element:
            self.item = max(1, int(element.group(1)))
            self.total = max(1, int(element.group(2)))
            return None
        pourcentage = _PERCENT_RE.search(ligne)
        if not pourcentage:
            return None
        valeur = float(pourcentage.group(1))
        global_pct = ((self.item - 1) + valeur / 100.0) / self.total * 100.0
        return max(0.0, min(99.9, global_pct))


def download(
    job: Job,
    work_dir: Path,
    tools: ToolResolver,
    should_stop,
    on_progress,
) -> None:
    """Télécharge une vidéo, une playlist ou extrait l'audio."""
    work_dir.mkdir(parents=True, exist_ok=True)
    commande = build_command(job, work_dir, tools.resolve("yt-dlp"), tools.resolve("ffmpeg"))
    etat = _ProgressState()
    progression = ProgressThrottle(on_progress)

    def lire_ligne(ligne: str) -> None:
        valeur = etat.update(ligne)
        if valeur is not None:
            progression.update(valeur)

    resultat = run_process(
        commande,
        cwd=work_dir,
        should_stop=should_stop,
        on_line=lire_ligne,
    )
    if resultat.stopped:
        raise DownloadStopped()
    if resultat.returncode != 0:
        raise DownloadError(failure_message("yt-dlp a échoué", resultat))
