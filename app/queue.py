"""File d'attente : parallélisme, pause, reprise, annulation et reprise après redémarrage."""

from __future__ import annotations

import os
import threading
from collections.abc import Callable, Mapping
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import Config, ensure_config_file, save_config, validate_language, validate_max_parallel
from .db import ACTIVE_STATUSES, Database, Job
from .detect import resolve_kind, validate_audio_format, validate_quality
from .downloaders import files, images, video
from .downloaders.common import ToolResolver, move_outputs, remove_tree
from .errors import DownloadError, DownloadStopped, QueueError

Downloader = Callable[[Job, Path, ToolResolver, Callable[[], bool], Callable[[float], None]], None]


class EngineLock:
    """Verrou de fichier : un seul moteur « run » par dossier de données."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._fd: int | None = None

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR)
        try:
            if os.fstat(fd).st_size == 0:
                os.write(fd, b"\0")
            os.lseek(fd, 0, os.SEEK_SET)
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            # Le PID est écrit après l'octet verrouillé.
            os.lseek(fd, 1, os.SEEK_SET)
            os.write(fd, str(os.getpid()).encode("ascii"))
            os.ftruncate(fd, 1 + len(str(os.getpid())))
        except OSError as exc:
            os.close(fd)
            raise QueueError(
                "Un autre moteur Grabpool utilise déjà ce dossier de données. "
                "Attendez la fin de « run » ou arrêtez-le avant de relancer."
            ) from exc
        self._fd = fd

    def release(self) -> None:
        if self._fd is None:
            return
        fd = self._fd
        self._fd = None
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError:
            pass
        finally:
            os.close(fd)

    def __enter__(self) -> "EngineLock":
        self.acquire()
        return self

    def __exit__(self, *_: object) -> None:
        self.release()


@dataclass
class RunSummary:
    """Bilan d'une exécution de la file."""

    completed: int = 0
    errors: int = 0
    paused: int = 0
    cancelled: int = 0

    def add(self, status: str) -> None:
        if status == "completed":
            self.completed += 1
        elif status == "error":
            self.errors += 1
        elif status == "paused":
            self.paused += 1
        elif status == "cancelled":
            self.cancelled += 1


class DownloadQueue:
    """Service principal du moteur : ajout, actions sur la file et exécution."""

    def __init__(
        self,
        data_dir: Path,
        config: Config | None = None,
        tools: ToolResolver | None = None,
        downloaders: Mapping[str, Downloader] | None = None,
    ):
        self.data_dir = Path(data_dir).expanduser().resolve()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.config = config or ensure_config_file(self.data_dir)
        self.config.download_dir.mkdir(parents=True, exist_ok=True)
        (self.data_dir / "tmp").mkdir(parents=True, exist_ok=True)
        self.db = Database(self.data_dir)
        self.db.initialize()
        self.tools = tools or ToolResolver(self.data_dir)
        self.downloaders = dict(downloaders) if downloaders is not None else None

    # ------------------------------------------------------------------ ajout

    def add(
        self,
        url: str,
        *,
        kind: str = "auto",
        quality: str = "best",
        group: bool | None = None,
        audio_format: str = "mp3",
        make_cbz: bool | None = None,
        dest_dir: Path | str | None = None,
    ) -> Job:
        """Ajoute un lien à la file avec le type et les options choisis."""
        url_propre = (url or "").strip()
        type_final = resolve_kind(url_propre, kind)
        validate_quality(quality)
        validate_audio_format(audio_format)

        if make_cbz is None:
            cbz = type_final == "images"
        else:
            cbz = bool(make_cbz)
        groupe = bool(group) if type_final in ("video", "music") and group is not None else False

        if dest_dir is None:
            destination = self.config.download_dir
        else:
            destination = Path(dest_dir).expanduser()
            if not destination.is_absolute():
                destination = Path.cwd() / destination
            destination = destination.resolve()
        try:
            destination.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise QueueError(f"Impossible de créer le dossier de destination « {destination} » : {exc}") from exc

        return self.db.add_job(
            url=url_propre,
            kind=type_final,
            quality=quality,
            group_requested=groupe,
            audio_format=audio_format,
            make_cbz=cbz,
            dest_dir=destination,
        )

    def update_config(
        self,
        *,
        download_dir: Path | str | None = None,
        max_parallel: int | None = None,
        language: str | None = None,
    ) -> Config:
        """Modifie et enregistre la configuration."""
        nouvelle_destination = self.config.download_dir
        if download_dir is not None:
            chemin = Path(download_dir).expanduser()
            if not chemin.is_absolute():
                chemin = Path.cwd() / chemin
            nouvelle_destination = chemin.resolve()
            try:
                nouvelle_destination.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                raise QueueError(
                    f"Impossible de créer le dossier de destination « {nouvelle_destination} » : {exc}"
                ) from exc

        nouveau_parallel = self.config.max_parallel
        if max_parallel is not None:
            nouveau_parallel = validate_max_parallel(max_parallel)

        nouvelle_langue = self.config.language
        if language is not None:
            nouvelle_langue = validate_language(language)

        config = Config(download_dir=nouvelle_destination, max_parallel=nouveau_parallel, language=nouvelle_langue)
        try:
            save_config(self.data_dir, config)
        except OSError as exc:
            raise QueueError(f"Impossible d'enregistrer la configuration : {exc}") from exc
        self.config = config
        return config

    # --------------------------------------------------------------- lecture

    def status_jobs(self) -> list[Job]:
        """Travaux en attente, en cours ou en pause."""
        return self.db.list_jobs(ACTIVE_STATUSES)

    def history(self, limit: int | None = None) -> list[Job]:
        """Travaux terminés, en erreur ou annulés."""
        return self.db.history(limit)

    # --------------------------------------------------------------- actions

    def _select_jobs(self, target: str | int) -> list[Job]:
        texte = str(target).strip()
        if texte.lower() == "all":
            return self.db.list_jobs()
        try:
            job_id = int(texte)
        except ValueError as exc:
            raise QueueError("Cible invalide. Utilisez un numéro de travail ou « all ».") from exc
        job = self.db.get_job(job_id)
        if job is None:
            raise QueueError(f"Travail #{job_id} introuvable.")
        return [job]

    def pause(self, target: str | int) -> list[tuple[str, Job]]:
        """Met en pause un travail ou toute la file."""
        resultats: list[tuple[str, Job]] = []
        for job in self._select_jobs(target):
            action, modifie = self.db.pause_job(job.id)
            if action not in ("missing", "noop") and modifie is not None:
                resultats.append((action, modifie))
        return resultats

    def resume(self, target: str | int) -> list[tuple[str, Job]]:
        """Remet en attente un travail en pause (ou annule une pause demandée)."""
        resultats: list[tuple[str, Job]] = []
        for job in self._select_jobs(target):
            action, modifie = self.db.resume_job(job.id)
            if action not in ("missing", "noop") and modifie is not None:
                resultats.append((action, modifie))
        return resultats

    def cancel(self, target: str | int) -> list[tuple[str, Job]]:
        """Annule un travail ou toute la file. Les fichiers partiels sont supprimés."""
        resultats: list[tuple[str, Job]] = []
        for job in self._select_jobs(target):
            action, modifie = self.db.cancel_job(job.id)
            if action in ("missing", "noop"):
                continue
            if action == "cancelled":
                self._cleanup_workdir(job.work_dir)
            if modifie is not None:
                resultats.append((action, modifie))
        return resultats

    def retry(self, target: str | int) -> list[tuple[str, Job]]:
        """Remet en attente un travail en erreur ou annulé."""
        resultats: list[tuple[str, Job]] = []
        for job in self._select_jobs(target):
            action, modifie = self.db.retry_job(job.id)
            if action in ("missing", "noop"):
                continue
            if job.status == "cancelled":
                self._cleanup_workdir(job.work_dir)
            if modifie is not None:
                resultats.append((action, modifie))
        return resultats

    def remove(self, target: str | int) -> list[tuple[str, Job]]:
        """Retire un travail de la base. Les fichiers déjà téléchargés sont conservés."""
        resultats: list[tuple[str, Job]] = []
        for job in self._select_jobs(target):
            action, modifie = self.db.delete_job(job.id)
            if action in ("missing", "noop"):
                continue
            if action == "removed":
                self._cleanup_workdir(job.work_dir)
            if modifie is not None:
                resultats.append((action, modifie))
        return resultats

    # ------------------------------------------------------------ exécution

    def run(
        self,
        max_parallel: int | None = None,
        on_event: Callable[[str], None] | None = None,
    ) -> RunSummary:
        """Traite la file jusqu'à ce qu'elle soit vide, en respectant la limite."""
        limite = validate_max_parallel(max_parallel if max_parallel is not None else self.config.max_parallel)
        emettre = on_event or (lambda _message: None)
        with EngineLock(self.data_dir / ".engine.lock"):
            repris = self.db.recover_interrupted()
            for job in repris:
                if job.status == "cancelled":
                    self._cleanup_workdir(job.work_dir)
                elif job.status == "queued":
                    emettre(f"Reprise après interruption #{job.id} : {job.url}")
            return self._run_loop(limite, emettre)

    def _run_loop(self, limite: int, emettre: Callable[[str], None]) -> RunSummary:
        resume = RunSummary()
        stop_event = threading.Event()
        active: dict[Future[str], int] = {}
        pool = ThreadPoolExecutor(max_workers=limite, thread_name_prefix="grabpool")

        def collecter(futur: Future[str]) -> None:
            job_id = active.pop(futur)
            try:
                statut = futur.result()
            except Exception as exc:  # filet de sécurité : le moteur ne doit pas mourir
                message = f"Erreur interne : {exc}"
                try:
                    self.db.finish_error(job_id, message)
                except Exception:
                    pass
                emettre(f"Erreur #{job_id} : {message}")
                statut = "error"
            resume.add(statut)

        try:
            while True:
                while len(active) < limite and not stop_event.is_set():
                    job = self.db.claim_next()
                    if job is None:
                        break
                    emettre(f"Démarrage #{job.id} [{job.kind}] : {job.url}")
                    futur = pool.submit(self._process_job, job, stop_event, emettre)
                    active[futur] = job.id

                if not active:
                    break

                finis, _ = wait(list(active.keys()), timeout=0.2, return_when=FIRST_COMPLETED)
                for futur in finis:
                    collecter(futur)
        except KeyboardInterrupt:
            stop_event.set()
            emettre("Arrêt demandé : mise en pause des téléchargements en cours...")
        except BaseException:
            stop_event.set()
            raise
        finally:
            # Laisse aux téléchargements en cours le temps de s'arrêter proprement.
            while active:
                try:
                    finis, _ = wait(list(active.keys()), timeout=0.5, return_when=FIRST_COMPLETED)
                except KeyboardInterrupt:
                    stop_event.set()
                    continue
                for futur in finis:
                    collecter(futur)
            pool.shutdown(wait=True)
        return resume

    def _run_downloader(
        self,
        job: Job,
        work_dir: Path,
        should_stop: Callable[[], bool],
        on_progress: Callable[[float], None],
    ) -> None:
        if self.downloaders is not None:
            fonction = self.downloaders.get(job.kind)
            if fonction is None:
                raise DownloadError(f"Aucun téléchargeur pour le type « {job.kind} ».")
        else:
            fonction = {
                "video": video.download,
                "music": video.download,
                "images": images.download,
                "file": files.download,
            }[job.kind]
        fonction(job, work_dir, self.tools, should_stop, on_progress)

    def _process_job(self, job: Job, stop_event: threading.Event, emettre: Callable[[str], None]) -> str:
        work_dir = job.work_dir
        work_dir.mkdir(parents=True, exist_ok=True)

        def should_stop() -> bool:
            return stop_event.is_set() or self.db.stop_requested(job.id)

        def on_progress(valeur: float) -> None:
            self.db.update_progress(job.id, valeur)

        try:
            self._run_downloader(job, work_dir, should_stop, on_progress)
        except DownloadStopped:
            frais = self.db.get_job(job.id)
            if frais is not None and frais.cancel_requested:
                self.db.finish_cancelled(job.id)
                self._cleanup_workdir(work_dir)
                emettre(f"Annulé #{job.id} : {job.url}")
                return "cancelled"
            self.db.finish_paused(job.id)
            emettre(f"En pause #{job.id} : {job.url}")
            return "paused"
        except Exception as exc:
            message = str(exc).strip() or exc.__class__.__name__
            self.db.finish_error(job.id, message)
            emettre(f"Erreur #{job.id} : {message}")
            return "error"

        frais = self.db.get_job(job.id)
        if frais is None:
            return "error"
        if frais.cancel_requested:
            self.db.finish_cancelled(job.id)
            self._cleanup_workdir(work_dir)
            emettre(f"Annulé #{job.id} : {job.url}")
            return "cancelled"

        try:
            outputs = move_outputs(work_dir, Path(frais.dest_dir))
        except Exception as exc:
            message = str(exc).strip() or "Impossible de déplacer les fichiers téléchargés."
            self.db.finish_error(job.id, message)
            emettre(f"Erreur #{job.id} : {message}")
            return "error"

        self.db.finish_completed(job.id, outputs)
        self._cleanup_workdir(work_dir)
        emettre(f"Terminé #{job.id} : {len(outputs)} fichier(s) -> {frais.dest_dir}")
        return "completed"

    def _cleanup_workdir(self, work_dir: Path) -> None:
        """Supprime un dossier de travail, uniquement s'il est sous data_dir/tmp."""
        tmp_root = (self.data_dir / "tmp").resolve()
        try:
            cible = Path(work_dir).resolve()
        except OSError:
            return
        if cible == tmp_root or not cible.is_relative_to(tmp_root):
            return
        remove_tree(cible)

    def stop_note(self) -> str:
        """Texte d'aide affiché par la commande run."""
        return "La file s'arrête quand il n'y a plus de travail. Ctrl+C met les téléchargements en pause."
