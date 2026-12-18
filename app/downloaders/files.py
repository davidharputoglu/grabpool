"""Téléchargement direct de fichiers avec aria2c (reprise et connexions multiples)."""

from __future__ import annotations

import re
from pathlib import Path

from ..db import Job
from ..errors import DownloadError, DownloadStopped
from .common import ProgressThrottle, ToolResolver, failure_message, parse_percent, run_process

_PERCENT_RE = re.compile(r"\((\d+(?:\.\d+)?)%\)")


def build_command(job: Job, work_dir: Path, aria2c: list[str]) -> list[str]:
    """Construit la commande aria2c : 4 connexions, reprise, 5 essais."""
    return [
        *aria2c,
        "--dir",
        str(work_dir),
        "--continue=true",
        "--split=4",
        "--max-connection-per-server=4",
        "--min-split-size=1M",
        "--max-tries=5",
        "--retry-wait=2",
        "--connect-timeout=10",
        "--timeout=30",
        "--auto-file-renaming=false",
        "--allow-overwrite=false",
        "--summary-interval=1",
        "--console-log-level=warn",
        "--enable-color=false",
        "--download-result=hide",
        "--file-allocation=none",
        "--",
        job.url,
    ]


def download(
    job: Job,
    work_dir: Path,
    tools: ToolResolver,
    should_stop,
    on_progress,
) -> None:
    """Télécharge un fichier direct. aria2c reprend avec son fichier de contrôle .aria2."""
    work_dir.mkdir(parents=True, exist_ok=True)
    commande = build_command(job, work_dir, tools.resolve("aria2c"))
    progression = ProgressThrottle(on_progress)

    def lire_ligne(ligne: str) -> None:
        pourcentage = parse_percent(ligne, _PERCENT_RE)
        if pourcentage is not None:
            progression.update(pourcentage)

    resultat = run_process(
        commande,
        cwd=work_dir,
        should_stop=should_stop,
        on_line=lire_ligne,
    )
    if resultat.stopped:
        raise DownloadStopped()
    if resultat.returncode != 0:
        raise DownloadError(failure_message("aria2c a échoué", resultat))
