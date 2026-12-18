"""Serveur web local de Grabpool : interface moderne et API JSON.

Le serveur écoute uniquement sur 127.0.0.1 par défaut. Il réutilise le même
moteur, la même base SQLite et les mêmes outils que la ligne de commande.
"""

from __future__ import annotations

import json
import threading
import time
import webbrowser
from collections import deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from . import __version__
from .config import Config
from .db import ACTIVE_STATUSES, FINISHED_STATUSES, Job
from .detect import VALID_AUDIO_FORMATS, VALID_KINDS, VALID_QUALITIES
from .errors import GrabpoolError, QueueError
from .queue import DownloadQueue, RunSummary

STATIC_DIR = Path(__file__).resolve().parent / "static"
LOGO_PATH = STATIC_DIR / "logo.png"
MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".json": "application/json; charset=utf-8",
}
ACTIONS = ("pause", "resume", "cancel", "retry", "remove")
MAX_BODY_BYTES = 1024 * 1024


def _job_to_dict(job: Job) -> dict[str, object]:
    """Représentation JSON d'un travail, sans le dossier de travail interne."""
    return {
        "id": job.id,
        "url": job.url,
        "kind": job.kind,
        "quality": job.quality,
        "group_requested": job.group_requested,
        "audio_format": job.audio_format,
        "make_cbz": job.make_cbz,
        "dest_dir": str(job.dest_dir),
        "status": job.status,
        "progress": round(float(job.progress), 1),
        "title": job.title,
        "error": job.error,
        "attempts": job.attempts,
        "pause_requested": job.pause_requested,
        "cancel_requested": job.cancel_requested,
        "created_at": job.created_at,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
        "outputs": list(job.outputs),
    }


def _config_to_dict(config: Config) -> dict[str, object]:
    return {
        "download_dir": str(config.download_dir),
        "max_parallel": config.max_parallel,
        "language": config.language,
    }


class ApiError(Exception):
    """Erreur d'API avec son code HTTP."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


class WebEngine(threading.Thread):
    """Traite automatiquement la file en arrière-plan pour l'interface."""

    def __init__(self, service: DownloadQueue):
        super().__init__(name="grabpool-web-engine", daemon=True)
        self.service = service
        self._stop_event = threading.Event()
        self._wake = threading.Event()
        self._lock = threading.Lock()
        self._running = False
        self._auto = True
        self._last_error: str | None = None
        self._events: deque[dict[str, str]] = deque(maxlen=40)

    # ------------------------------------------------------------- pilotage

    def wake(self) -> None:
        self._wake.set()

    def set_auto(self, enabled: bool) -> bool:
        with self._lock:
            self._auto = bool(enabled)
            if enabled:
                self._last_error = None
        self.wake()
        return self.auto

    @property
    def auto(self) -> bool:
        with self._lock:
            return self._auto

    def emit(self, message: str) -> None:
        """Ajoute un événement horodaté à l'activité récente."""
        entree = {"time": datetime.now().strftime("%H:%M:%S"), "message": message}
        with self._lock:
            self._events.append(entree)

    def state(self) -> dict[str, object]:
        with self._lock:
            return {
                "running": self._running,
                "auto": self._auto,
                "last_error": self._last_error,
                "events": list(self._events),
            }

    # ------------------------------------------------------------- boucle

    def _has_work(self) -> bool:
        try:
            return bool(self.service.db.list_jobs(("queued", "downloading")))
        except Exception:
            return False

    def _run_once(self) -> None:
        with self._lock:
            self._running = True
            self._last_error = None
        try:
            resume = self.service.run(on_event=self.emit)
            if resume.completed or resume.errors or resume.paused or resume.cancelled:
                self.emit(
                    "File traitée : "
                    f"{resume.completed} terminé(s), {resume.errors} erreur(s), "
                    f"{resume.paused} en pause, {resume.cancelled} annulé(s)."
                )
        except QueueError as exc:
            with self._lock:
                self._last_error = str(exc)
            self._stop_event.wait(2.0)
        except Exception as exc:  # le serveur doit rester disponible
            with self._lock:
                self._last_error = str(exc).strip() or exc.__class__.__name__
            self._stop_event.wait(2.0)
        finally:
            with self._lock:
                self._running = False

    def run(self) -> None:
        while not self._stop_event.is_set():
            if self.auto and self._has_work():
                self._run_once()
                continue
            self._wake.wait(0.8)
            self._wake.clear()

    def shutdown(self, timeout: float = 8.0) -> None:
        """Arrête le moteur et remet les téléchargements en cours en attente."""
        self._stop_event.set()
        self._wake.set()
        actifs = []
        try:
            actifs = [job.id for job in self.service.status_jobs() if job.status == "downloading"]
            for job_id in actifs:
                self.service.pause(job_id)
        except Exception:
            actifs = []
        if self.is_alive():
            self.join(timeout=timeout)
        # Au prochain démarrage, ces travaux reprendront automatiquement.
        for job_id in actifs:
            try:
                job = self.service.db.get_job(job_id)
                if job is not None and job.status == "paused":
                    self.service.resume(job_id)
            except Exception:
                pass


class WebApp:
    """État partagé par les requêtes HTTP : service, moteur et configuration."""

    def __init__(self, service: DownloadQueue):
        self.service = service
        self.engine = WebEngine(service)
        self._config_lock = threading.Lock()
        self.started_at = time.time()

    # ------------------------------------------------------------- état

    def state(self) -> dict[str, object]:
        actifs = self.service.status_jobs()
        historique = self.service.history(limit=200)
        tous = self.service.db.list_jobs()
        stats = {statut: 0 for statut in ("queued", "downloading", "paused", "completed", "error", "cancelled")}
        for job in tous:
            stats[job.status] = stats.get(job.status, 0) + 1
        actifs_tries = sorted(
            actifs,
            key=lambda job: ({"downloading": 0, "paused": 1, "queued": 2}.get(job.status, 3), job.id),
        )
        return {
            "version": __version__,
            "config": _config_to_dict(self.service.config),
            "data_dir": str(self.service.data_dir),
            "engine": self.engine.state(),
            "stats": {**stats, "total": len(tous)},
            "jobs": [_job_to_dict(job) for job in actifs_tries],
            "history": [_job_to_dict(job) for job in historique],
        }

    # ------------------------------------------------------------- ajout

    def add_jobs(self, payload: dict[str, object]) -> dict[str, object]:
        urls_brutes = payload.get("urls")
        if not isinstance(urls_brutes, list) or not urls_brutes:
            raise ApiError(400, "Ajoutez au moins un lien.")
        urls = [str(url).strip() for url in urls_brutes if str(url).strip()]
        if not urls:
            raise ApiError(400, "Ajoutez au moins un lien.")
        if len(urls) > 200:
            raise ApiError(400, "Trop de liens à la fois (200 au maximum).")

        kind = payload.get("kind", "auto")
        if kind not in ("auto", *VALID_KINDS):
            raise ApiError(400, f"Type inconnu : {kind}.")
        quality = payload.get("quality", "best")
        if quality not in VALID_QUALITIES:
            raise ApiError(400, f"Qualité inconnue : {quality}.")
        audio_format = payload.get("audio_format", "mp3")
        if audio_format not in VALID_AUDIO_FORMATS:
            raise ApiError(400, f"Format audio inconnu : {audio_format}.")

        group_valeur = payload.get("group")
        if group_valeur is not None and not isinstance(group_valeur, bool):
            raise ApiError(400, "L'option « groupe » est invalide.")
        cbz_valeur = payload.get("cbz")
        if cbz_valeur is not None and not isinstance(cbz_valeur, bool):
            raise ApiError(400, "L'option « cbz » est invalide.")
        dest_dir = payload.get("dest_dir")
        if dest_dir is not None:
            if not isinstance(dest_dir, str):
                raise ApiError(400, "Le dossier de destination est invalide.")
            dest_dir = dest_dir.strip() or None

        ajoutes: list[dict[str, object]] = []
        erreurs: list[dict[str, str]] = []
        with self._config_lock:
            for url in urls:
                try:
                    job = self.service.add(
                        url,
                        kind=kind,
                        quality=quality,
                        group=group_valeur,
                        audio_format=audio_format,
                        make_cbz=cbz_valeur,
                        dest_dir=dest_dir,
                    )
                except GrabpoolError as exc:
                    erreurs.append({"url": url, "message": str(exc)})
                    continue
                ajoutes.append(_job_to_dict(job))
        if ajoutes:
            self.engine.wake()
        return {"added": ajoutes, "errors": erreurs}

    # ------------------------------------------------------------- actions

    def run_action(self, payload: dict[str, object]) -> dict[str, object]:
        action = payload.get("action")
        target = payload.get("target")
        if action not in ACTIONS:
            raise ApiError(400, "Action inconnue.")
        if target is None or (isinstance(target, str) and not target.strip()):
            raise ApiError(400, "Travail cible manquant.")
        try:
            resultats = getattr(self.service, action)(target)
        except GrabpoolError as exc:
            raise ApiError(400, str(exc)) from exc
        if action in ("resume", "retry"):
            self.engine.wake()
        return {
            "results": [
                {"action": nom, "job": _job_to_dict(job)}
                for nom, job in resultats
                if job is not None
            ]
        }

    # ------------------------------------------------------------- config

    def update_config(self, payload: dict[str, object]) -> dict[str, object]:
        download_dir = payload.get("download_dir")
        if download_dir is not None and (not isinstance(download_dir, str) or not download_dir.strip()):
            raise ApiError(400, "Le dossier de téléchargement est invalide.")
        max_parallel = payload.get("max_parallel")
        if max_parallel is not None and (isinstance(max_parallel, bool) or not isinstance(max_parallel, int)):
            raise ApiError(400, "Le nombre de téléchargements en parallèle doit être un entier.")
        language = payload.get("language")
        if language is not None and not isinstance(language, str):
            raise ApiError(400, "La langue est invalide.")
        with self._config_lock:
            try:
                config = self.service.update_config(
                    download_dir=download_dir.strip() if isinstance(download_dir, str) else None,
                    max_parallel=max_parallel,
                    language=language,
                )
            except GrabpoolError as exc:
                raise ApiError(400, str(exc)) from exc
        self.engine.wake()
        return {"config": _config_to_dict(config)}

    def set_engine(self, payload: dict[str, object]) -> dict[str, object]:
        auto = payload.get("auto")
        if not isinstance(auto, bool):
            raise ApiError(400, "Valeur « auto » invalide.")
        self.engine.set_auto(auto)
        return {"engine": self.engine.state()}


def _resolve_static(name: str) -> Path | None:
    """Retourne un fichier statique autorisé, ou None."""
    propre = unquote(name).strip("/")
    if not propre or "/" in propre or "\\" in propre or ".." in propre:
        return None
    chemin = (STATIC_DIR / propre).resolve()
    try:
        chemin.relative_to(STATIC_DIR.resolve())
    except ValueError:
        return None
    return chemin if chemin.is_file() else None


class GrabpoolHTTPServer(ThreadingHTTPServer):
    """Serveur HTTP local qui expose l'application Grabpool."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], app: WebApp):
        self.app = app
        super().__init__(address, WebHandler)


class WebHandler(BaseHTTPRequestHandler):
    """Routes de l'interface et de l'API JSON."""

    protocol_version = "HTTP/1.1"
    server: GrabpoolHTTPServer

    def log_message(self, _format: str, *_args: object) -> None:
        # Journal discret : le serveur est utilisé en local.
        pass

    # ------------------------------------------------------------- réponses

    def _common_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'",
        )

    def _send_bytes(
        self,
        body: bytes,
        content_type: str,
        status: int = 200,
        *,
        cache: str = "no-store",
    ) -> None:
        self.send_response(status)
        self._common_headers()
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_json(self, data: object, status: int = 200) -> None:
        corps = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self._send_bytes(corps, "application/json; charset=utf-8", status)

    def _send_file(self, path: Path, cache: str = "no-cache") -> None:
        try:
            contenu = path.read_bytes()
        except OSError:
            self._send_json({"error": "Fichier introuvable."}, 404)
            return
        type_mime = MIME_TYPES.get(path.suffix.lower(), "application/octet-stream")
        self._send_bytes(contenu, type_mime, 200, cache=cache)

    def _not_found(self) -> None:
        if self.path.startswith("/api/"):
            self._send_json({"error": "Route inconnue."}, 404)
        else:
            self._send_json({"error": "Introuvable."}, 404)

    # ------------------------------------------------------------- GET

    def do_GET(self) -> None:
        chemin = urlparse(self.path).path
        app = self.server.app
        try:
            if chemin == "/api/state":
                self._send_json(app.state())
                return
            if chemin in ("/", "/index.html"):
                self._send_file(STATIC_DIR / "index.html")
                return
            if chemin in ("/favicon.ico", "/logo.png", "/static/logo.png"):
                self._send_file(LOGO_PATH, cache="public, max-age=86400")
                return
            if chemin.startswith("/static/"):
                fichier = _resolve_static(chemin[len("/static/"):])
                if fichier is None:
                    self._not_found()
                    return
                self._send_file(fichier)
                return
            self._not_found()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def do_HEAD(self) -> None:
        self.do_GET()

    # ------------------------------------------------------------- POST

    def _read_json(self) -> dict[str, object]:
        longueur_brute = self.headers.get("Content-Length")
        try:
            longueur = int(longueur_brute) if longueur_brute else 0
        except ValueError as exc:
            raise ApiError(400, "Requête invalide.") from exc
        if longueur <= 0:
            raise ApiError(400, "Corps de requête vide.")
        if longueur > MAX_BODY_BYTES:
            raise ApiError(413, "Requête trop volumineuse.")
        brut = self.rfile.read(longueur)
        try:
            donnees = json.loads(brut.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise ApiError(400, "JSON invalide.") from exc
        if not isinstance(donnees, dict):
            raise ApiError(400, "Objet JSON attendu.")
        return donnees

    def do_POST(self) -> None:
        chemin = urlparse(self.path).path
        app = self.server.app
        try:
            if chemin not in ("/api/jobs", "/api/action", "/api/config", "/api/engine"):
                self._not_found()
                return
            payload = self._read_json()
            if chemin == "/api/jobs":
                self._send_json(app.add_jobs(payload))
            elif chemin == "/api/action":
                self._send_json(app.run_action(payload))
            elif chemin == "/api/config":
                self._send_json(app.update_config(payload))
            else:
                self._send_json(app.set_engine(payload))
        except ApiError as exc:
            self._send_json({"error": exc.message}, exc.status)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception:
            self._send_json({"error": "Erreur interne du serveur."}, 500)


class WebServer:
    """Enveloppe pratique pour lancer et arrêter le serveur (CLI et tests)."""

    def __init__(self, app: WebApp, host: str = "127.0.0.1", port: int = 0):
        self.app = app
        self.httpd = GrabpoolHTTPServer((host, port), app)
        self.host, self.port = self.httpd.server_address[:2]
        self.url = f"http://{self.host}:{self.port}/"
        self._thread = threading.Thread(
            target=self.httpd.serve_forever,
            kwargs={"poll_interval": 0.1},
            name="grabpool-web",
            daemon=True,
        )

    def start(self, *, engine: bool = True) -> "WebServer":
        if engine:
            self.app.engine.start()
        self._thread.start()
        return self

    def stop(self) -> None:
        if self._thread.is_alive():
            self.httpd.shutdown()
        self.httpd.server_close()
        if self._thread.is_alive():
            self._thread.join(timeout=5)
        self.app.engine.shutdown()


def serve(
    service: DownloadQueue,
    *,
    host: str = "127.0.0.1",
    port: int = 8765,
    open_browser: bool = True,
) -> int:
    """Lance l'interface web jusqu'à Ctrl+C. Retourne un code de sortie."""
    if not 1 <= int(port) <= 65535:
        raise QueueError("Le port doit être un entier entre 1 et 65535.")
    app = WebApp(service)
    try:
        serveur = WebServer(app, host=host, port=int(port))
    except OSError as exc:
        raise QueueError(f"Impossible d'écouter sur {host}:{port} : {exc}") from exc

    serveur.app.engine.start()
    serveur._thread.start()
    print(f"Grabpool {__version__} — interface web : {serveur.url}")
    print(f"Dossier de données : {service.data_dir}")
    print("Appuyez sur Ctrl+C pour arrêter.")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(serveur.url)).start()
    try:
        while serveur._thread.is_alive():
            serveur._thread.join(timeout=0.5)
    except KeyboardInterrupt:
        print("\nArrêt de Grabpool...")
    finally:
        if serveur._thread.is_alive():
            serveur.httpd.shutdown()
        serveur.httpd.server_close()
        serveur.app.engine.shutdown()
        if serveur._thread.is_alive():
            serveur._thread.join(timeout=5)
    return 0
