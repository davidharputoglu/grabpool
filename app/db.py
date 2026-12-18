"""Base SQLite de Grabpool : travaux, file d'attente et historique."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Sequence

STATUSES = ("queued", "downloading", "paused", "completed", "error", "cancelled")
ACTIVE_STATUSES = ("queued", "downloading", "paused")
FINISHED_STATUSES = ("completed", "error", "cancelled")


def utc_now() -> str:
    """Date et heure UTC, au format ISO 8601."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class Job:
    """Un téléchargement enregistré dans la base."""

    id: int
    url: str
    kind: str
    quality: str
    group_requested: bool
    audio_format: str
    make_cbz: bool
    dest_dir: Path
    work_dir: Path
    status: str
    progress: float
    title: str | None
    error: str | None
    attempts: int
    pause_requested: bool
    cancel_requested: bool
    created_at: str
    started_at: str | None
    finished_at: str | None
    outputs: tuple[str, ...]


class Database:
    """Accès SQLite. Chaque opération ouvre sa propre connexion (WAL)."""

    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir).expanduser().resolve()
        self.path = self.data_dir / "grabpool.db"

    def connect(self) -> sqlite3.Connection:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=30000")
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        conn = self.connect()
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def initialize(self) -> None:
        """Crée la table des travaux si nécessaire."""
        with self._transaction() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    quality TEXT NOT NULL DEFAULT 'best',
                    group_requested INTEGER NOT NULL DEFAULT 0,
                    audio_format TEXT NOT NULL DEFAULT 'mp3',
                    make_cbz INTEGER NOT NULL DEFAULT 0,
                    dest_dir TEXT NOT NULL,
                    work_dir TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'queued',
                    progress REAL NOT NULL DEFAULT 0,
                    title TEXT,
                    error TEXT,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    pause_requested INTEGER NOT NULL DEFAULT 0,
                    cancel_requested INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    started_at TEXT,
                    finished_at TEXT,
                    outputs TEXT NOT NULL DEFAULT '[]'
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status, id)")
            conn.execute("PRAGMA user_version = 1")

    @staticmethod
    def _from_row(row: sqlite3.Row) -> Job:
        try:
            outputs = tuple(json.loads(row["outputs"] or "[]"))
        except ValueError:
            outputs = ()
        return Job(
            id=row["id"],
            url=row["url"],
            kind=row["kind"],
            quality=row["quality"],
            group_requested=bool(row["group_requested"]),
            audio_format=row["audio_format"],
            make_cbz=bool(row["make_cbz"]),
            dest_dir=Path(row["dest_dir"]),
            work_dir=Path(row["work_dir"]),
            status=row["status"],
            progress=float(row["progress"] or 0.0),
            title=row["title"],
            error=row["error"],
            attempts=int(row["attempts"] or 0),
            pause_requested=bool(row["pause_requested"]),
            cancel_requested=bool(row["cancel_requested"]),
            created_at=row["created_at"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
            outputs=outputs,
        )

    @staticmethod
    def _get(conn: sqlite3.Connection, job_id: int) -> Job | None:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return Database._from_row(row) if row is not None else None

    def add_job(
        self,
        *,
        url: str,
        kind: str,
        quality: str,
        group_requested: bool,
        audio_format: str,
        make_cbz: bool,
        dest_dir: Path,
    ) -> Job:
        """Ajoute un travail en attente et retourne l'enregistrement créé."""
        with self._transaction() as conn:
            curseur = conn.execute(
                """
                INSERT INTO jobs (
                    url, kind, quality, group_requested, audio_format, make_cbz,
                    dest_dir, work_dir, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, '', 'queued', ?)
                """,
                (
                    url,
                    kind,
                    quality,
                    int(group_requested),
                    audio_format,
                    int(make_cbz),
                    str(dest_dir),
                    utc_now(),
                ),
            )
            job_id = int(curseur.lastrowid)
            # Le dossier de travail est propre au travail : tmp/job-<id>.
            work_dir = self.data_dir / "tmp" / f"job-{job_id}"
            conn.execute("UPDATE jobs SET work_dir = ? WHERE id = ?", (str(work_dir), job_id))
            job = self._get(conn, job_id)
            assert job is not None
            return job

    def get_job(self, job_id: int) -> Job | None:
        conn = self.connect()
        try:
            return self._get(conn, job_id)
        finally:
            conn.close()

    def list_jobs(self, statuses: Sequence[str] | None = None) -> list[Job]:
        """Liste les travaux par identifiant croissant, avec filtre facultatif."""
        if statuses is not None and not statuses:
            return []
        conn = self.connect()
        try:
            if statuses is None:
                lignes = conn.execute("SELECT * FROM jobs ORDER BY id ASC").fetchall()
            else:
                marques = ",".join("?" for _ in statuses)
                lignes = conn.execute(
                    f"SELECT * FROM jobs WHERE status IN ({marques}) ORDER BY id ASC",
                    tuple(statuses),
                ).fetchall()
            return [self._from_row(ligne) for ligne in lignes]
        finally:
            conn.close()

    def history(self, limit: int | None = None) -> list[Job]:
        """Historique : travaux terminés, en erreur ou annulés, du plus récent au plus ancien."""
        requete = (
            "SELECT * FROM jobs WHERE status IN ('completed', 'error', 'cancelled') "
            "ORDER BY COALESCE(finished_at, created_at) DESC, id DESC"
        )
        params: tuple[object, ...] = ()
        if limit is not None:
            requete += " LIMIT ?"
            params = (limit,)
        conn = self.connect()
        try:
            return [self._from_row(ligne) for ligne in conn.execute(requete, params).fetchall()]
        finally:
            conn.close()

    def claim_next(self) -> Job | None:
        """Prend le premier travail en attente et le passe « en cours »."""
        with self._transaction() as conn:
            ligne = conn.execute(
                "SELECT id FROM jobs WHERE status = 'queued' AND pause_requested = 0 "
                "AND cancel_requested = 0 ORDER BY id ASC LIMIT 1"
            ).fetchone()
            if ligne is None:
                return None
            job_id = int(ligne["id"])
            curseur = conn.execute(
                """
                UPDATE jobs
                SET status = 'downloading', started_at = ?, finished_at = NULL,
                    attempts = attempts + 1, error = NULL, outputs = '[]',
                    progress = 0, pause_requested = 0, cancel_requested = 0
                WHERE id = ? AND status = 'queued'
                """,
                (utc_now(), job_id),
            )
            if curseur.rowcount != 1:
                return None
            return self._get(conn, job_id)

    def update_progress(self, job_id: int, progress: float) -> None:
        """Met à jour la progression (0 à 100) d'un travail en cours."""
        valeur = max(0.0, min(100.0, float(progress)))
        with self._transaction() as conn:
            conn.execute(
                "UPDATE jobs SET progress = ? WHERE id = ? AND status = 'downloading'",
                (valeur, job_id),
            )

    def stop_requested(self, job_id: int) -> bool:
        """Indique si une pause ou une annulation a été demandée pour ce travail."""
        conn = self.connect()
        try:
            ligne = conn.execute(
                "SELECT pause_requested, cancel_requested FROM jobs WHERE id = ?", (job_id,)
            ).fetchone()
            return bool(ligne and (ligne["pause_requested"] or ligne["cancel_requested"]))
        finally:
            conn.close()

    def pause_job(self, job_id: int) -> tuple[str, Job | None]:
        """Pause immédiate si en attente, sinon demande l'arrêt du processus en cours."""
        with self._transaction() as conn:
            job = self._get(conn, job_id)
            if job is None:
                return "missing", None
            if job.status in ("queued", "paused"):
                if job.status == "paused":
                    return "noop", job
                conn.execute(
                    "UPDATE jobs SET status = 'paused', pause_requested = 0, "
                    "cancel_requested = 0, finished_at = NULL WHERE id = ?",
                    (job_id,),
                )
                return "paused", self._get(conn, job_id)
            if job.status == "downloading":
                if job.pause_requested:
                    return "noop", job
                conn.execute(
                    "UPDATE jobs SET pause_requested = 1, cancel_requested = 0 WHERE id = ?",
                    (job_id,),
                )
                return "pause_requested", self._get(conn, job_id)
            return "noop", job

    def resume_job(self, job_id: int) -> tuple[str, Job | None]:
        """Remet en attente un travail en pause, ou annule une pause encore en attente."""
        with self._transaction() as conn:
            job = self._get(conn, job_id)
            if job is None:
                return "missing", None
            if job.status == "paused":
                conn.execute(
                    "UPDATE jobs SET status = 'queued', pause_requested = 0, "
                    "cancel_requested = 0, finished_at = NULL, error = NULL WHERE id = ?",
                    (job_id,),
                )
                return "queued", self._get(conn, job_id)
            if job.status == "downloading" and job.pause_requested:
                conn.execute("UPDATE jobs SET pause_requested = 0 WHERE id = ?", (job_id,))
                return "pause_cancelled", self._get(conn, job_id)
            return "noop", job

    def cancel_job(self, job_id: int) -> tuple[str, Job | None]:
        """Annule un travail. Un travail en cours est arrêté par le moteur."""
        with self._transaction() as conn:
            job = self._get(conn, job_id)
            if job is None:
                return "missing", None
            if job.status in ("queued", "paused", "error"):
                conn.execute(
                    "UPDATE jobs SET status = 'cancelled', pause_requested = 0, "
                    "cancel_requested = 0, finished_at = ? WHERE id = ?",
                    (utc_now(), job_id),
                )
                return "cancelled", self._get(conn, job_id)
            if job.status == "downloading":
                if job.cancel_requested:
                    return "noop", job
                conn.execute(
                    "UPDATE jobs SET cancel_requested = 1, pause_requested = 0 WHERE id = ?",
                    (job_id,),
                )
                return "cancel_requested", self._get(conn, job_id)
            return "noop", job

    def retry_job(self, job_id: int) -> tuple[str, Job | None]:
        """Remet en attente un travail en erreur ou annulé, sans effacer les fichiers partiels."""
        with self._transaction() as conn:
            job = self._get(conn, job_id)
            if job is None:
                return "missing", None
            if job.status not in ("error", "cancelled"):
                return "noop", job
            conn.execute(
                """
                UPDATE jobs
                SET status = 'queued', pause_requested = 0, cancel_requested = 0,
                    error = NULL, progress = 0, outputs = '[]', finished_at = NULL,
                    started_at = NULL
                WHERE id = ?
                """,
                (job_id,),
            )
            return "queued", self._get(conn, job_id)

    def delete_job(self, job_id: int) -> tuple[str, Job | None]:
        """Supprime un travail de la base. Refuse tant qu'il est en cours."""
        with self._transaction() as conn:
            job = self._get(conn, job_id)
            if job is None:
                return "missing", None
            if job.status == "downloading":
                return "busy", job
            conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
            return "removed", job

    def finish_completed(self, job_id: int, outputs: Sequence[Path | str]) -> Job | None:
        """Marque un travail en cours comme terminé et enregistre les fichiers produits."""
        with self._transaction() as conn:
            job = self._get(conn, job_id)
            if job is None or job.status != "downloading":
                return job
            conn.execute(
                """
                UPDATE jobs
                SET status = 'completed', progress = 100, pause_requested = 0,
                    cancel_requested = 0, finished_at = ?, error = NULL, outputs = ?
                WHERE id = ?
                """,
                (utc_now(), json.dumps([str(p) for p in outputs], ensure_ascii=False), job_id),
            )
            return self._get(conn, job_id)

    def finish_error(self, job_id: int, message: str) -> Job | None:
        """Marque un travail en cours en erreur et conserve le message."""
        with self._transaction() as conn:
            job = self._get(conn, job_id)
            if job is None or job.status != "downloading":
                return job
            conn.execute(
                """
                UPDATE jobs
                SET status = 'error', pause_requested = 0, cancel_requested = 0,
                    finished_at = ?, error = ?
                WHERE id = ?
                """,
                (utc_now(), (message or "Erreur inconnue.")[:4000], job_id),
            )
            return self._get(conn, job_id)

    def finish_paused(self, job_id: int) -> Job | None:
        """Marque comme en pause un travail en cours dont le processus a été arrêté."""
        with self._transaction() as conn:
            job = self._get(conn, job_id)
            if job is None or job.status != "downloading":
                return job
            conn.execute(
                "UPDATE jobs SET status = 'paused', pause_requested = 0, cancel_requested = 0 WHERE id = ?",
                (job_id,),
            )
            return self._get(conn, job_id)

    def finish_cancelled(self, job_id: int) -> Job | None:
        """Marque comme annulé un travail en cours dont le processus a été arrêté."""
        with self._transaction() as conn:
            job = self._get(conn, job_id)
            if job is None or job.status != "downloading":
                return job
            conn.execute(
                """
                UPDATE jobs
                SET status = 'cancelled', pause_requested = 0, cancel_requested = 0,
                    finished_at = ?
                WHERE id = ?
                """,
                (utc_now(), job_id),
            )
            return self._get(conn, job_id)

    def recover_interrupted(self) -> list[Job]:
        """Répare les travaux restés « en cours » après un arrêt brutal du moteur.

        - annulation demandée : le travail devient annulé ;
        - pause demandée : le travail devient en pause ;
        - sinon : le travail retourne en attente pour reprendre au redémarrage.
        """
        with self._transaction() as conn:
            lignes = conn.execute("SELECT * FROM jobs WHERE status = 'downloading' ORDER BY id").fetchall()
            modifies: list[Job] = []
            for ligne in lignes:
                job = self._from_row(ligne)
                if job.cancel_requested:
                    conn.execute(
                        "UPDATE jobs SET status = 'cancelled', pause_requested = 0, "
                        "cancel_requested = 0, finished_at = ? WHERE id = ?",
                        (utc_now(), job.id),
                    )
                elif job.pause_requested:
                    conn.execute(
                        "UPDATE jobs SET status = 'paused', pause_requested = 0, "
                        "cancel_requested = 0 WHERE id = ?",
                        (job.id,),
                    )
                else:
                    conn.execute(
                        "UPDATE jobs SET status = 'queued', pause_requested = 0, "
                        "cancel_requested = 0, progress = 0, error = NULL, "
                        "finished_at = NULL, started_at = NULL WHERE id = ?",
                        (job.id,),
                    )
                modifie = self._get(conn, job.id)
                if modifie is not None:
                    modifies.append(modifie)
            # Aucun drapeau ne doit rester sur un travail qui n'est plus en cours.
            conn.execute(
                "UPDATE jobs SET pause_requested = 0, cancel_requested = 0 "
                "WHERE status NOT IN ('downloading') AND (pause_requested != 0 OR cancel_requested != 0)"
            )
            return modifies
