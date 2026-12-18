"""Tests du serveur web local : interface, API JSON, moteur et configuration."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from app.config import Config, load_config
from app.errors import QueueError
from app.queue import DownloadQueue, EngineLock
from app.web import WebApp, WebServer, serve


def _fake_file_downloader(job, work_dir, tools, should_stop, on_progress) -> None:
    on_progress(50.0)
    (Path(work_dir) / "fichier.bin").write_bytes(b"contenu de test")
    on_progress(100.0)


def _request(url: str, payload=None, *, raw: bytes | None = None):
    data = raw
    headers: dict[str, str] = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
    if data is not None:
        headers["Content-Type"] = "application/json"
    requete = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(requete, timeout=5) as reponse:
            return reponse.status, reponse.headers.get("Content-Type", ""), reponse.read()
    except urllib.error.HTTPError as erreur:
        return erreur.code, erreur.headers.get("Content-Type", ""), erreur.read()


def _get_json(url: str):
    status, _type, corps = _request(url)
    return status, json.loads(corps.decode("utf-8"))


def _post_json(url: str, payload):
    status, _type, corps = _request(url, payload)
    return status, json.loads(corps.decode("utf-8"))


def _creer_serveur(tmp_path: Path, *, engine: bool = False) -> WebServer:
    service = DownloadQueue(
        tmp_path / "data",
        config=Config(download_dir=tmp_path / "out", max_parallel=2),
        downloaders={"file": _fake_file_downloader},
    )
    app = WebApp(service)
    return WebServer(app, port=0).start(engine=engine)


@pytest.fixture
def web(tmp_path: Path):
    serveur = _creer_serveur(tmp_path)
    try:
        yield serveur, tmp_path
    finally:
        serveur.stop()


@pytest.fixture
def web_moteur(tmp_path: Path):
    serveur = _creer_serveur(tmp_path, engine=True)
    try:
        yield serveur, tmp_path
    finally:
        serveur.stop()


def _attendre(predicat, timeout: float = 8.0):
    limite = time.monotonic() + timeout
    dernier = None
    while time.monotonic() < limite:
        dernier = predicat()
        if dernier:
            return dernier
        time.sleep(0.1)
    return dernier


# ------------------------------------------------------------------ interface


def test_page_et_fichiers_statiques(web) -> None:
    serveur, _tmp = web
    status, type_mime, corps = _request(serveur.url)
    assert status == 200
    assert type_mime.startswith("text/html")
    page = corps.decode("utf-8")
    assert "Grabpool" in page
    assert 'data-theme="turquoise"' in page
    assert "Avertissement" in page
    assert "MIT" in page
    assert "David HARPUTOGLU" in page
    assert "/static/theme-init.js" in page
    assert "/static/style.css" in page
    assert "/static/app.js" in page

    for chemin, attendu in (
        ("/static/style.css", 'html[data-theme="noir"]'),
        ("/static/app.js", "Aigue-marine"),
        ("/static/theme-init.js", "grabpool.theme"),
    ):
        status, _type, contenu = _request(serveur.url.rstrip("/") + chemin)
        assert status == 200
        assert attendu.encode("utf-8") in contenu

    status, type_mime, logo = _request(serveur.url.rstrip("/") + "/static/logo.png")
    assert status == 200
    assert type_mime == "image/png"
    assert logo.startswith(b"\x89PNG")

    status, _type, _corps = _request(serveur.url.rstrip("/") + "/static/..%2Fweb.py")
    assert status == 404
    status, _type, corps = _request(serveur.url.rstrip("/") + "/api/inconnue")
    assert status == 404
    assert "error" in json.loads(corps.decode("utf-8"))


def test_tous_les_themes_presents(web) -> None:
    serveur, _tmp = web
    _status, _type, css = _request(serveur.url.rstrip("/") + "/static/style.css")
    _status, _type, js = _request(serveur.url.rstrip("/") + "/static/app.js")
    texte_css = css.decode("utf-8")
    texte_js = js.decode("utf-8")
    for theme in ("turquoise", "aigue-marine", "ocean", "amethyste", "emeraude", "ambre", "rose", "sombre", "noir"):
        assert f'html[data-theme="{theme}"]' in texte_css
        assert f'id: "{theme}"' in texte_js


# ------------------------------------------------------------------ état et configuration


def test_etat_initial(web) -> None:
    serveur, tmp = web
    status, data = _get_json(serveur.url + "api/state")
    assert status == 200
    assert data["version"] == "0.1"
    assert data["data_dir"] == str((tmp / "data").resolve())
    assert data["config"] == {"download_dir": str((tmp / "out").resolve()), "max_parallel": 2, "language": "fr"}
    assert data["jobs"] == []
    assert data["history"] == []
    assert data["stats"]["total"] == 0
    assert data["engine"]["auto"] is True
    assert data["engine"]["running"] is False
    assert data["engine"]["events"] == []


def test_configuration_enregistree_et_validee(web) -> None:
    serveur, tmp = web
    nouveau = tmp / "nouveau dossier"
    status, data = _post_json(serveur.url + "api/config", {"download_dir": str(nouveau), "max_parallel": 4})
    assert status == 200
    assert data["config"] == {"download_dir": str(nouveau.resolve()), "max_parallel": 4, "language": "fr"}
    config = load_config(tmp / "data")
    assert config.download_dir == nouveau.resolve()
    assert config.max_parallel == 4

    status, data = _post_json(serveur.url + "api/config", {"download_dir": str(tmp / "out"), "max_parallel": 0})
    assert status == 400
    assert "parallèle" in data["error"]
    assert load_config(tmp / "data").max_parallel == 4

    status, data = _post_json(serveur.url + "api/config", {"max_parallel": "4"})
    assert status == 400
    assert "entier" in data["error"]

    status, data = _post_json(serveur.url + "api/config", {"download_dir": "   "})
    assert status == 400
    assert "dossier" in data["error"].lower()

    _status, etat = _get_json(serveur.url + "api/state")
    assert etat["config"]["max_parallel"] == 4


def test_langue_enregistree_et_validee(web) -> None:
    serveur, tmp = web
    status, data = _post_json(serveur.url + "api/config", {"language": "tr"})
    assert status == 200
    assert data["config"]["language"] == "tr"
    assert load_config(tmp / "data").language == "tr"

    status, data = _post_json(serveur.url + "api/config", {"language": "xx"})
    assert status == 400
    assert "Langue inconnue" in data["error"]
    assert load_config(tmp / "data").language == "tr"

    _status, etat = _get_json(serveur.url + "api/state")
    assert etat["config"]["language"] == "tr"


def test_fichiers_i18n_et_langues(web) -> None:
    serveur, _tmp = web
    from app.config import LANGUAGES

    base = serveur.url.rstrip("/")
    _status, _type, page = _request(base)
    texte = page.decode("utf-8")
    for fichier in ("i18n.js", "i18n-main.js", "i18n-main2.js", "i18n-turkic.js", "i18n-turkic2.js", "i18n-turkic3.js", "i18n-turkic4.js"):
        assert f"/static/{fichier}" in texte
        status, _type, contenu = _request(base + f"/static/{fichier}")
        assert status == 200, fichier
        assert contenu
    for langue in LANGUAGES:
        assert f'"{langue}"' in texte or langue in ("fr", "en", "es", "it", "pt", "ar", "tr", "az", "tk", "uz", "kk", "ky", "tt", "ba", "cv", "sah", "ug", "kaa", "gag", "crh")
    _status, _type, moteur = _request(base + "/static/i18n.js")
    for langue in LANGUAGES:
        assert f'code: "{langue}"'.encode("utf-8") in moteur


# ------------------------------------------------------------------ ajout de liens


def test_ajout_de_plusieurs_liens_et_erreurs(web) -> None:
    serveur, tmp = web
    destination = tmp / "perso"
    status, data = _post_json(
        serveur.url + "api/jobs",
        {
            "urls": [
                "https://example.com/video.mp4",
                "magnet:?xt=urn:btih:123",
                "https://example.com/photo.jpg",
                "https://example.com/archive.zip",
            ],
            "kind": "auto",
            "quality": "720p",
            "audio_format": "opus",
            "group": True,
            "cbz": False,
            "dest_dir": str(destination),
        },
    )
    assert status == 200
    assert [job["kind"] for job in data["added"]] == ["video", "images", "file"]
    assert len(data["errors"]) == 1
    assert "magnet" in data["errors"][0]["url"]
    assert "torrent" in data["errors"][0]["message"].lower()
    video, images, fichier = data["added"]
    assert video["group_requested"] is True
    assert video["quality"] == "720p"
    assert images["make_cbz"] is False
    assert all(job["dest_dir"] == str(destination.resolve()) for job in data["added"])
    assert all(job["status"] == "queued" for job in data["added"])

    _status, etat = _get_json(serveur.url + "api/state")
    assert [job["id"] for job in etat["jobs"]] == [1, 2, 3]
    assert etat["stats"]["queued"] == 3
    assert etat["stats"]["total"] == 3


def test_ajout_requetes_invalides(web) -> None:
    serveur, _tmp = web
    for payload, extrait in (
        ({"urls": []}, "au moins un lien"),
        ({"urls": ["   "]}, "au moins un lien"),
        ({"urls": "https://example.com/a.bin"}, "au moins un lien"),
        ({"urls": ["https://example.com/a.bin"], "kind": "inconnu"}, "Type inconnu"),
        ({"urls": ["https://example.com/a.bin"], "quality": "8k"}, "Qualité inconnue"),
        ({"urls": ["https://example.com/a.bin"], "audio_format": "wav"}, "Format audio inconnu"),
        ({"urls": ["https://example.com/a.bin"], "group": "oui"}, "groupe"),
        ({"urls": ["https://example.com/a.bin"], "cbz": 1}, "cbz"),
    ):
        status, data = _post_json(serveur.url + "api/jobs", payload)
        assert status == 400, payload
        assert extrait in data["error"], payload

    status, _type, corps = _request(serveur.url + "api/jobs", raw=b"pas du json")
    assert status == 400
    assert "JSON" in json.loads(corps.decode("utf-8"))["error"]

    status, _type, corps = _request(serveur.url + "api/jobs", raw=b"[]")
    assert status == 400

    status, data = _post_json(serveur.url + "api/inconnue", {})
    assert status == 404


# ------------------------------------------------------------------ actions


def test_actions_pause_reprise_annulation_essai_suppression(web) -> None:
    serveur, _tmp = web
    _status, ajout = _post_json(
        serveur.url + "api/jobs",
        {"urls": ["https://example.com/fichier.bin"], "kind": "file"},
    )
    job_id = ajout["added"][0]["id"]

    status, data = _post_json(serveur.url + "api/action", {"action": "pause", "target": str(job_id)})
    assert status == 200
    assert data["results"][0]["action"] == "paused"
    assert data["results"][0]["job"]["status"] == "paused"

    status, data = _post_json(serveur.url + "api/action", {"action": "resume", "target": str(job_id)})
    assert status == 200
    assert data["results"][0]["action"] == "queued"
    assert data["results"][0]["job"]["status"] == "queued"

    status, data = _post_json(serveur.url + "api/action", {"action": "cancel", "target": "all"})
    assert status == 200
    assert data["results"][0]["action"] == "cancelled"
    _status, etat = _get_json(serveur.url + "api/state")
    assert etat["jobs"] == []
    assert etat["history"][0]["status"] == "cancelled"

    status, data = _post_json(serveur.url + "api/action", {"action": "retry", "target": str(job_id)})
    assert status == 200
    assert data["results"][0]["job"]["status"] == "queued"

    status, data = _post_json(serveur.url + "api/action", {"action": "remove", "target": str(job_id)})
    assert status == 200
    assert data["results"][0]["action"] == "removed"
    _status, etat = _get_json(serveur.url + "api/state")
    assert etat["stats"]["total"] == 0

    status, data = _post_json(serveur.url + "api/action", {"action": "inconnue", "target": "1"})
    assert status == 400
    status, data = _post_json(serveur.url + "api/action", {"action": "pause"})
    assert status == 400
    status, data = _post_json(serveur.url + "api/action", {"action": "pause", "target": "999"})
    assert status == 400
    assert "introuvable" in data["error"]


def test_action_retire_refusee_pendant_telechargement(web) -> None:
    serveur, tmp = web
    _status, ajout = _post_json(
        serveur.url + "api/jobs",
        {"urls": ["https://example.com/fichier.bin"], "kind": "file"},
    )
    job_id = ajout["added"][0]["id"]
    # Simule un travail en cours dans la base.
    with serveur.app.service.db._transaction() as conn:
        conn.execute("UPDATE jobs SET status = 'downloading' WHERE id = ?", (job_id,))
    status, data = _post_json(serveur.url + "api/action", {"action": "remove", "target": str(job_id)})
    assert status == 200
    assert data["results"][0]["action"] == "busy"


# ------------------------------------------------------------------ moteur


def test_moteur_traite_la_file_automatiquement(web_moteur) -> None:
    serveur, tmp = web_moteur
    status, ajout = _post_json(
        serveur.url + "api/jobs",
        {"urls": ["https://example.com/fichier.bin"], "kind": "file"},
    )
    assert status == 200

    def termine():
        _status, etat = _get_json(serveur.url + "api/state")
        return etat if etat["stats"]["completed"] == 1 else None

    etat = _attendre(termine)
    assert etat, _get_json(serveur.url + "api/state")
    assert etat["jobs"] == []
    assert etat["history"][0]["status"] == "completed"
    assert etat["history"][0]["progress"] == pytest.approx(100.0)
    assert etat["history"][0]["outputs"] == [str((tmp / "out" / "fichier.bin").resolve())]
    assert (tmp / "out" / "fichier.bin").read_bytes() == b"contenu de test"
    assert etat["engine"]["auto"] is True
    assert etat["engine"]["last_error"] is None
    assert any("Terminé #" in evenement["message"] for evenement in etat["engine"]["events"])


def test_moteur_automatique_desactivable(web_moteur) -> None:
    serveur, _tmp = web_moteur
    status, data = _post_json(serveur.url + "api/engine", {"auto": False})
    assert status == 200
    assert data["engine"]["auto"] is False

    status, _data = _post_json(serveur.url + "api/engine", {"auto": "non"})
    assert status == 400

    _post_json(
        serveur.url + "api/jobs",
        {"urls": ["https://example.com/fichier.bin"], "kind": "file"},
    )
    time.sleep(1.1)
    _status, etat = _get_json(serveur.url + "api/state")
    assert etat["stats"]["queued"] == 1
    assert etat["engine"]["auto"] is False

    status, data = _post_json(serveur.url + "api/engine", {"auto": True})
    assert status == 200
    assert data["engine"]["auto"] is True

    etat = _attendre(lambda: _get_json(serveur.url + "api/state")[1] if _get_json(serveur.url + "api/state")[1]["stats"]["completed"] == 1 else None)
    assert etat


def test_moteur_signale_un_autre_moteur_actif(web_moteur) -> None:
    serveur, tmp = web_moteur
    verrou = EngineLock(tmp / "data" / ".engine.lock")
    verrou.acquire()
    try:
        _post_json(
            serveur.url + "api/jobs",
            {"urls": ["https://example.com/fichier.bin"], "kind": "file"},
        )

        def erreur_visible():
            _status, etat = _get_json(serveur.url + "api/state")
            return etat if etat["engine"]["last_error"] else None

        etat = _attendre(erreur_visible, timeout=6.0)
        assert etat, _get_json(serveur.url + "api/state")
        assert "autre moteur" in etat["engine"]["last_error"]
    finally:
        verrou.release()

    etat = _attendre(lambda: _get_json(serveur.url + "api/state")[1] if _get_json(serveur.url + "api/state")[1]["stats"]["completed"] == 1 else None)
    assert etat
    assert etat["engine"]["last_error"] is None


# ------------------------------------------------------------------ CLI


def test_cli_web_parse_et_port_invalide(tmp_path: Path) -> None:
    from app.cli import build_parser

    args = build_parser().parse_args(["web"])
    assert args.handler.__name__ == "cmd_web"
    assert args.host == "127.0.0.1"
    assert args.port == 8765
    assert args.open_browser is True

    args = build_parser().parse_args(["web", "--port", "9001", "--no-open", "--host", "127.0.0.1"])
    assert args.port == 9001
    assert args.open_browser is False

    service = DownloadQueue(
        tmp_path / "data",
        config=Config(download_dir=tmp_path / "out"),
        downloaders={"file": _fake_file_downloader},
    )
    with pytest.raises(QueueError, match="port"):
        serve(service, port=70000, open_browser=False)
