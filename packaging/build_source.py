"""Construit les archives du code source de Grabpool (.tar.gz et .zip).

Usage : python packaging/build_source.py [DOSSIER_SORTIE]
Fonctionne sous Windows et Linux, sans outil externe.
"""

from __future__ import annotations

import sys
import tarfile
import zipfile
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
INCLUS = ("app", "tests", "assets", "packaging", "pyproject.toml", "README.md", "LICENSE", ".gitignore")
EXCLUS_DOSSIERS = {"__pycache__", ".pytest_cache", ".tools", "build", "dist", ".venv"}
EXCLUS_SUFFIXES = {".pyc", ".pyo", ".db", ".db-wal", ".db-shm", ".webp"}


def _version() -> str:
    for ligne in (RACINE / "pyproject.toml").read_text(encoding="utf-8").splitlines():
        if ligne.startswith("version = "):
            return ligne.split('"')[1]
    raise SystemExit("Version introuvable dans pyproject.toml.")


def _fichiers() -> list[Path]:
    resultat: list[Path] = []
    for nom in INCLUS:
        chemin = RACINE / nom
        if chemin.is_file():
            resultat.append(chemin)
            continue
        if not chemin.is_dir():
            continue
        for fichier in sorted(chemin.rglob("*")):
            if not fichier.is_file():
                continue
            relatif = fichier.relative_to(RACINE)
            if any(partie in EXCLUS_DOSSIERS for partie in relatif.parts):
                continue
            if fichier.suffix.lower() in EXCLUS_SUFFIXES or fichier.name.endswith((".egg-info",)):
                continue
            resultat.append(fichier)
    return resultat


def main() -> int:
    version = _version()
    sortie = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else RACINE / "dist" / "source"
    sortie.mkdir(parents=True, exist_ok=True)
    fichiers = _fichiers()
    prefixe = f"grabpool-{version}"

    archive_tar = sortie / f"{prefixe}-source.tar.gz"
    with tarfile.open(archive_tar, "w:gz") as tar:
        for fichier in fichiers:
            tar.add(fichier, arcname=f"{prefixe}/{fichier.relative_to(RACINE).as_posix()}")

    archive_zip = sortie / f"{prefixe}-source.zip"
    with zipfile.ZipFile(archive_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fichier in fichiers:
            zf.write(fichier, arcname=f"{prefixe}/{fichier.relative_to(RACINE).as_posix()}")

    print(f"Archive créée : {archive_tar} ({len(fichiers)} fichiers)")
    print(f"Archive créée : {archive_zip} ({len(fichiers)} fichiers)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
