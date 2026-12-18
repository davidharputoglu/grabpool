"""Outils communs aux téléchargeurs : binaires, processus, progression, déplacement."""

from __future__ import annotations

import importlib.util
import os
import platform
import queue
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping, Sequence

from ..errors import DownloadError, ToolNotFound

TOOL_ENV = {
    "yt-dlp": "GRABPOOL_YTDLP",
    "gallery-dl": "GRABPOOL_GALLERY_DL",
    "aria2c": "GRABPOOL_ARIA2C",
    "ffmpeg": "GRABPOOL_FFMPEG",
}
TOOL_MODULES = {
    "yt-dlp": "yt_dlp",
    "gallery-dl": "gallery_dl",
}
TEMP_SUFFIXES = (".part", ".ytdl", ".aria2", ".tmp", ".temp")


def tool_platform() -> str:
    """Nom du dossier de binaires pour la plateforme courante (ex. windows-x64)."""
    systeme = platform.system().lower()
    machine = platform.machine().lower()
    if machine in ("amd64", "x86_64", "x64"):
        arch = "x64"
    elif machine in ("armv7l", "armv6l", "armv8l", "arm"):
        arch = "armv7"
    elif machine in ("aarch64", "arm64"):
        arch = "arm64"
    else:
        arch = machine or "inconnu"
    return f"{systeme}-{arch}"


@dataclass(frozen=True)
class ProcessResult:
    """Résultat d'un processus externe."""

    returncode: int
    stopped: bool
    output_tail: tuple[str, ...]


class ToolResolver:
    """Trouve yt-dlp, gallery-dl, aria2c et ffmpeg.

    Ordre de recherche : override de test, variable d'environnement GRABPOOL_*,
    dossier tools/ du projet ou des données, PATH, scripts Python, module Python.
    """

    def __init__(
        self,
        data_dir: Path | None = None,
        overrides: Mapping[str, str | Sequence[str]] | None = None,
    ):
        self.data_dir = Path(data_dir).expanduser().resolve() if data_dir else None
        self.overrides = dict(overrides or {})
        self.project_root = Path(__file__).resolve().parents[2]

    def _names(self, name: str) -> list[str]:
        if os.name == "nt":
            return [f"{name}.exe", name]
        return [name]

    def _candidate_dirs(self) -> list[Path]:
        plateforme = tool_platform()
        racine = self.project_root
        dossiers: list[Path] = []
        if self.data_dir is not None:
            dossiers += [self.data_dir / "tools" / plateforme, self.data_dir / "tools"]
        if getattr(sys, "frozen", False):
            # Exécutable autonome : outils placés à côté de l'exécutable.
            exe_dir = Path(sys.executable).resolve().parent
            dossiers += [exe_dir / "tools" / plateforme, exe_dir / "tools", exe_dir]
        dossiers += [
            racine / "tools" / plateforme,
            racine / "app" / "tools" / plateforme,
            racine / "tools",
            racine / "app" / "tools",
        ]
        return dossiers

    @staticmethod
    def _executable(path: Path) -> bool:
        return path.is_file() and (os.name == "nt" or os.access(path, os.X_OK))

    def _override_to_command(self, name: str, valeur: str | Sequence[str]) -> list[str]:
        if not isinstance(valeur, str):
            return [str(valeur[0]), *[str(p) for p in valeur[1:]]]
        texte = valeur.strip()
        if not texte:
            raise ToolNotFound(f"Outil introuvable : {name} (variable {TOOL_ENV.get(name, name)} vide).")
        chemin = Path(texte).expanduser()
        if chemin.is_file():
            return [str(chemin)]
        trouve = shutil.which(texte)
        if trouve:
            return [trouve]
        morceaux = [p.strip('"') for p in shlex.split(texte, posix=(os.name != "nt")) if p.strip('"')]
        if not morceaux:
            raise ToolNotFound(f"Commande invalide pour {name} : {texte}")
        premier = Path(morceaux[0]).expanduser()
        if premier.is_file() or shutil.which(morceaux[0]):
            return morceaux
        raise ToolNotFound(
            f"Outil introuvable : {name} (valeur de {TOOL_ENV.get(name, name)} : {texte})."
        )

    def resolve(self, name: str) -> list[str]:
        """Retourne la commande à lancer pour un outil, ou lève ToolNotFound."""
        if name not in TOOL_ENV:
            raise ToolNotFound(f"Outil inconnu : {name}.")

        if name in self.overrides:
            return self._override_to_command(name, self.overrides[name])

        variable = TOOL_ENV[name]
        valeur_env = os.environ.get(variable)
        if valeur_env and valeur_env.strip():
            return self._override_to_command(name, valeur_env)

        noms = self._names(name)
        for dossier in self._candidate_dirs():
            for nom_fichier in noms:
                candidat = dossier / nom_fichier
                if self._executable(candidat):
                    return [str(candidat)]

        for nom_fichier in noms:
            trouve = shutil.which(nom_fichier)
            if trouve:
                return [trouve]

        for nom_fichier in noms:
            scripts = Path(sys.executable).resolve().parent / nom_fichier
            if self._executable(scripts):
                return [str(scripts)]

        module = TOOL_MODULES.get(name)
        if module and importlib.util.find_spec(module) is not None:
            if getattr(sys, "frozen", False):
                # Exécutable autonome : l'outil embarqué est relancé via --tool.
                return [sys.executable, "--tool", module]
            return [sys.executable, "-m", module]

        raise ToolNotFound(
            f"Outil introuvable : {name}. Installez-le, placez-le dans "
            f"tools/{tool_platform()}/ ou définissez {variable}."
        )


def _read_output(flux, file_attente: "queue.Queue[object]") -> None:
    """Lit la sortie d'un processus dans un fil, ligne par ligne."""
    try:
        for ligne in iter(flux.readline, ""):
            file_attente.put(ligne.rstrip("\r\n"))
    except (OSError, ValueError):
        pass
    finally:
        try:
            flux.close()
        except OSError:
            pass
        file_attente.put(_EOF)


_EOF = object()


def _terminate_process_tree(proc: subprocess.Popen[str]) -> None:
    """Arrête un processus et ses enfants (ffmpeg, etc.)."""
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=15,
        )
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
        return

    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        proc.wait(timeout=5)
        return
    except subprocess.TimeoutExpired:
        pass
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except ProcessLookupError:
        return
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass


def run_process(
    command: Sequence[str],
    *,
    cwd: Path | None = None,
    should_stop: Callable[[], bool] | None = None,
    on_line: Callable[[str], None] | None = None,
    env: Mapping[str, str] | None = None,
) -> ProcessResult:
    """Lance un outil, lit sa sortie, et l'arrête proprement si on le demande."""
    environnement = os.environ.copy()
    environnement["PYTHONIOENCODING"] = "utf-8"
    environnement["PYTHONUTF8"] = "1"
    if env:
        environnement.update(env)

    options: dict[str, object] = {}
    if os.name == "nt":
        options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        options["start_new_session"] = True

    try:
        proc = subprocess.Popen(
            [str(p) for p in command],
            cwd=str(cwd) if cwd is not None else None,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=environnement,
            **options,
        )
    except OSError as exc:
        raise DownloadError(f"Impossible de lancer « {command[0]} » : {exc}") from exc

    file_attente: "queue.Queue[object]" = queue.Queue()
    lecteur = threading.Thread(target=_read_output, args=(proc.stdout, file_attente), daemon=True)
    lecteur.start()
    arreter = should_stop or (lambda: False)
    queue_lignes: deque[str] = deque(maxlen=12)
    stopped = False

    try:
        while True:
            try:
                element = file_attente.get(timeout=0.15)
            except queue.Empty:
                if arreter():
                    stopped = True
                    _terminate_process_tree(proc)
                    break
                continue

            if element is _EOF:
                break

            ligne = str(element)
            if ligne.strip():
                queue_lignes.append(ligne)
            if on_line is not None:
                on_line(ligne)

            if arreter():
                stopped = True
                _terminate_process_tree(proc)
                break
    except BaseException:
        _terminate_process_tree(proc)
        raise
    finally:
        if not stopped and proc.poll() is None:
            # Sortie du fil principal sans fin normale : ne laisse pas d'orphelin.
            _terminate_process_tree(proc)

    code = proc.wait()
    lecteur.join(timeout=2)
    return ProcessResult(returncode=code, stopped=stopped, output_tail=tuple(queue_lignes))


def failure_message(prefix: str, result: ProcessResult) -> str:
    """Construit un message d'erreur court avec les dernières lignes de l'outil."""
    lignes = [ligne.strip() for ligne in result.output_tail if ligne.strip()]
    details = " | ".join(lignes[-3:])
    message = f"{prefix} (code {result.returncode})."
    if details:
        message += f" Dernières lignes : {details[:800]}"
    return message


class ProgressThrottle:
    """Limite les écritures de progression en base (pas à chaque ligne)."""

    def __init__(self, callback: Callable[[float], None], min_delta: float = 0.5, min_interval: float = 0.2):
        self.callback = callback
        self.min_delta = min_delta
        self.min_interval = min_interval
        self._last_value: float | None = None
        self._last_time = 0.0

    def update(self, value: float) -> None:
        valeur = round(max(0.0, min(100.0, float(value))), 1)
        maintenant = time.monotonic()
        if (
            self._last_value is None
            or abs(valeur - self._last_value) >= self.min_delta
            or maintenant - self._last_time >= 1.0
            or valeur >= 100.0
        ):
            self._last_value = valeur
            self._last_time = maintenant
            self.callback(valeur)


def is_temp_file(path: Path) -> bool:
    """Vrai pour un fichier partiel ou temporaire d'un outil de téléchargement."""
    nom = path.name.lower()
    if nom.endswith(TEMP_SUFFIXES):
        return True
    return ".part-frag" in nom or nom.endswith(".part.tmp")


def _unique_path(cible: Path) -> Path:
    """Ajoute « (1) », « (2) »… si un fichier du même nom existe déjà."""
    if not cible.exists():
        return cible
    compteur = 1
    while True:
        candidat = cible.with_name(f"{cible.stem} ({compteur}){cible.suffix}")
        if not candidat.exists():
            return candidat
        compteur += 1


def move_outputs(work_dir: Path, dest_dir: Path) -> list[Path]:
    """Déplace les fichiers finis du dossier de travail vers la destination."""
    work_dir = Path(work_dir).resolve()
    dest_dir = Path(dest_dir).resolve()
    if not work_dir.is_dir():
        raise DownloadError("Le dossier de travail du téléchargement est introuvable.")
    dest_dir.mkdir(parents=True, exist_ok=True)

    produits: list[Path] = []
    for source in sorted(work_dir.rglob("*")):
        if not source.is_file() or is_temp_file(source):
            continue
        relatif = source.relative_to(work_dir)
        cible = _unique_path(dest_dir / relatif)
        cible.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(cible))
        produits.append(cible)
    if not produits:
        raise DownloadError("Le téléchargement n'a produit aucun fichier.")
    return produits


def remove_tree(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)


def parse_percent(line: str, motif: re.Pattern[str]) -> float | None:
    """Extrait un pourcentage d'une ligne de sortie, ou None."""
    correspondance = motif.search(line)
    if not correspondance:
        return None
    try:
        return max(0.0, min(100.0, float(correspondance.group(1))))
    except ValueError:
        return None
