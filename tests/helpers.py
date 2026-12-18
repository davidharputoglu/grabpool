"""Outils de test : serveur HTTP local avec reprise (Range) et coupure simulée."""

from __future__ import annotations

import http.server
import mimetypes
import re
import socket
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse


@dataclass
class RequestLog:
    method: str
    path: str
    range_header: str | None
    status: int | None
    bytes_sent: int


class TestHTTPServer(http.server.ThreadingHTTPServer):
    """Serveur de test avec contrôle des coupures réseau."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, adresse: tuple[str, int], racine: Path):
        super().__init__(adresse, _Handler)
        self.root = Path(racine).resolve()
        self.requests: list[RequestLog] = []
        self.lock = threading.Lock()
        self.blocked_until = 0.0
        self.outage_seconds = 0.0
        # Chemin ("/fichier") -> nombre d'octets à envoyer avant de couper la connexion.
        self.cut_next: dict[str, int] = {}
        # Chemin -> (numéro de la requête GET, nombre d'octets avant coupure).
        self.cut_on_request: dict[str, tuple[int, int]] = {}
        self.request_counts: dict[str, int] = {}
        self.chunk_size = 64 * 1024
        self.chunk_delay = 0.0

    def is_blocked(self) -> bool:
        with self.lock:
            return time.monotonic() < self.blocked_until

    def log(self, entree: RequestLog) -> None:
        with self.lock:
            self.requests.append(entree)


class _Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: TestHTTPServer

    def log_message(self, _format: str, *_args: object) -> None:
        pass

    def _abort(self) -> None:
        """Ferme brutalement la connexion, comme une coupure réseau."""
        self.close_connection = True
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.connection.close()
        except OSError:
            pass

    def _send_error_json(self, code: int, message: str) -> None:
        corps = message.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(corps)))
        self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(corps)
        self.close_connection = True

    def do_HEAD(self) -> None:
        self._handle(envoyer_corps=False)

    def do_GET(self) -> None:
        self._handle(envoyer_corps=True)

    def _handle(self, envoyer_corps: bool) -> None:
        serveur = self.server
        chemin_url = unquote(urlparse(self.path).path)
        relatif = chemin_url.lstrip("/")
        chemin_fichier = (serveur.root / relatif).resolve() if relatif else serveur.root
        try:
            chemin_fichier.relative_to(serveur.root)
        except ValueError:
            self._send_error_json(403, "Chemin interdit")
            serveur.log(RequestLog(self.command, chemin_fichier.as_posix(), None, 403, 0))
            return

        if chemin_url == "/__blocked":
            # Point de contrôle utile pour les tests manuels.
            self._send_error_json(204, "")
            return

        if serveur.is_blocked():
            serveur.log(RequestLog(self.command, "/" + relatif, self.headers.get("Range"), None, 0))
            self.close_connection = True
            return

        if not chemin_fichier.is_file():
            self._send_error_json(404, "Introuvable")
            serveur.log(RequestLog(self.command, "/" + relatif, None, 404, 0))
            return

        taille = chemin_fichier.stat().st_size
        entete_range = self.headers.get("Range")
        debut, fin = 0, taille - 1
        statut = 200
        content_range: str | None = None

        if entete_range:
            correspondance = re.fullmatch(r"bytes=(\d*)-(\d*)", entete_range.strip())
            if not correspondance or (not correspondance.group(1) and not correspondance.group(2)):
                self._send_error_json(416, "Plage invalide")
                serveur.log(RequestLog(self.command, "/" + relatif, entete_range, 416, 0))
                return
            if not correspondance.group(1):
                longueur = int(correspondance.group(2))
                debut = max(0, taille - longueur)
                fin = taille - 1
            else:
                debut = int(correspondance.group(1))
                fin = int(correspondance.group(2)) if correspondance.group(2) else taille - 1
                fin = min(fin, taille - 1)
            if debut >= taille or fin < debut:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{taille}")
                self.send_header("Content-Length", "0")
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True
                serveur.log(RequestLog(self.command, "/" + relatif, entete_range, 416, 0))
                return
            statut = 206
            content_range = f"bytes {debut}-{fin}/{taille}"

        cle = "/" + relatif
        cut_bytes: int | None = None
        if envoyer_corps:
            with serveur.lock:
                numero = serveur.request_counts.get(cle, 0) + 1
                serveur.request_counts[cle] = numero
                if cle in serveur.cut_next:
                    cut_bytes = serveur.cut_next.pop(cle)
                else:
                    spec = serveur.cut_on_request.get(cle)
                    if spec is not None and spec[0] == numero:
                        cut_bytes = spec[1]
                if cut_bytes is not None and serveur.outage_seconds > 0:
                    serveur.blocked_until = time.monotonic() + serveur.outage_seconds

        longueur = fin - debut + 1
        self.send_response(statut)
        type_mime = mimetypes.guess_type(chemin_fichier.name)[0] or "application/octet-stream"
        self.send_header("Content-Type", type_mime)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(longueur))
        if content_range:
            self.send_header("Content-Range", content_range)
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        if not envoyer_corps:
            serveur.log(RequestLog(self.command, cle, entete_range, statut, 0))
            return

        a_envoyer = longueur if cut_bytes is None else min(longueur, max(0, cut_bytes))
        envoye = 0
        try:
            with open(chemin_fichier, "rb") as fichier:
                fichier.seek(debut)
                while envoye < a_envoyer:
                    bloc = fichier.read(min(serveur.chunk_size, a_envoyer - envoye))
                    if not bloc:
                        break
                    self.wfile.write(bloc)
                    self.wfile.flush()
                    envoye += len(bloc)
                    if serveur.chunk_delay:
                        time.sleep(serveur.chunk_delay)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass

        serveur.log(RequestLog(self.command, cle, entete_range, statut, envoye))
        if envoye < longueur:
            self._abort()


def start_test_server(racine: Path) -> tuple[TestHTTPServer, threading.Thread, str]:
    """Démarre le serveur sur un port libre de 127.0.0.1."""
    serveur = TestHTTPServer(("127.0.0.1", 0), racine)
    fil = threading.Thread(target=serveur.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    fil.start()
    base = f"http://127.0.0.1:{serveur.server_address[1]}"
    return serveur, fil, base


def stop_test_server(serveur: TestHTTPServer, fil: threading.Thread) -> None:
    serveur.shutdown()
    serveur.server_close()
    fil.join(timeout=5)
