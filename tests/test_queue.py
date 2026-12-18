"""Tests de la file d'attente : parallélisme, pause, reprise, reprise après arrêt."""

from __future__ import annotations

import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from app.config import Config
from app.downloaders.common import ToolResolver
from app.errors import DownloadError, DownloadStopped, LinkError, QueueError, UnsupportedLink
from app.queue import DownloadQueue
from tests.factories import make_job


def make_service(
    tmp_path: Path,
    downloaders: dict | None = None,
    max_parallel: int = 2,
) -> DownloadQueue:
    data_dir = tmp_path / "data"
    config = Config(download_dir=tmp_path / "downloads", max_parallel=max_parallel)
    return DownloadQueue(data_dir, config=config, tools=ToolResolver(data_dir), downloaders=downloaders or {})


def telechargement_immediat(job, work_dir, tools, should_stop, on_progress):
    """Faux téléchargeur : écrit un fichier final et signale 100 %."""
    (work_dir / "fichier.bin").write_bytes(job.url.encode("utf-8"))
    on_progress(100.0)


def test_add_types_et_options_par_defaut(tmp_path: Path) -> None:
    service = make_service(tmp_path)

    video = service.add("https://www.youtube.com/watch?v=abc")
    images = service.add("https://example.com/photo.jpg")
    audio = service.add("https://example.com/musique.mp3")

    assert video.kind == "video"
    assert video.quality == "best"
    assert video.group_requested is False
    assert video.make_cbz is False
    assert video.dest_dir == (tmp_path / "downloads").resolve()
    assert video.work_dir == (tmp_path / "data" / "tmp" / f"job-{video.id}").resolve()

    assert images.kind == "images"
    assert images.make_cbz is True

    assert audio.kind == "file"
    assert audio.quality == "best"


def test_add_options_explicites_et_destination_personnalisee(tmp_path: Path) -> None:
    service = make_service(tmp_path)
    destination = tmp_path / "mon dossier"
    job = service.add(
        "https://www.youtube.com/watch?v=abc",
        kind="music",
        quality="audio",
        group=True,
        audio_format="opus",
        make_cbz=True,
        dest_dir=destination,
    )
    assert job.kind == "music"
    assert job.quality == "audio"
    assert job.group_requested is True
    assert job.audio_format == "opus"
    assert job.make_cbz is True
    assert job.dest_dir == destination.resolve()
    assert destination.is_dir()

    # Le groupe n'a pas de sens pour une image : il reste à faux.
    image = service.add("https://example.com/photo.jpg", kind="images", group=True, make_cbz=False)
    assert image.group_requested is False
    assert image.make_cbz is False


def test_add_refuse_les_liens_et_options_invalides(tmp_path: Path) -> None:
    service = make_service(tmp_path)
    with pytest.raises(UnsupportedLink):
        service.add("magnet:?xt=urn:btih:123")
    with pytest.raises(LinkError):
        service.add("https://example.com/fichier.bin", quality="4k")
    with pytest.raises(LinkError):
        service.add("https://example.com/fichier.bin", audio_format="wav")
    with pytest.raises(LinkError):
        service.add("pas-un-lien")
    assert service.db.list_jobs() == []


def test_update_config(tmp_path: Path) -> None:
    service = make_service(tmp_path)
    nouvelle_destination = tmp_path / "ailleurs"
    config = service.update_config(download_dir=nouvelle_destination, max_parallel=3)
    assert config.download_dir == nouvelle_destination.resolve()
    assert config.max_parallel == 3
    assert service.config == config
    assert (service.data_dir / "config.json").is_file()
    with pytest.raises(QueueError):
        service.update_config(max_parallel=0)


def test_run_traite_la_file_en_attente(tmp_path: Path) -> None:
    service = make_service(tmp_path, {"file": telechargement_immediat})
    job = service.add("https://example.com/fichier.bin", kind="file")
    evenements: list[str] = []
    resume = service.run(on_event=evenements.append)
    assert resume.completed == 1
    assert resume.errors == 0
    frais = service.db.get_job(job.id)
    assert frais.status == "completed"
    assert frais.progress == 100.0
    assert frais.outputs == (str((tmp_path / "downloads" / "fichier.bin").resolve()),)
    assert (tmp_path / "downloads" / "fichier.bin").is_file()
    assert not frais.work_dir.exists()
    assert any("Démarrage" in ligne for ligne in evenements)
    assert any("Terminé" in ligne for ligne in evenements)


def test_parallelisme_respecte(tmp_path: Path) -> None:
    verrou = threading.Lock()
    etat = {"actifs": 0, "maximum": 0}

    def faux_lent(job, work_dir, tools, should_stop, on_progress):
        with verrou:
            etat["actifs"] += 1
            etat["maximum"] = max(etat["maximum"], etat["actifs"])
        try:
            time.sleep(0.25)
            (work_dir / "fichier.bin").write_text(job.url, encoding="utf-8")
        finally:
            with verrou:
                etat["actifs"] -= 1

    service = make_service(tmp_path, {"file": faux_lent}, max_parallel=2)
    for index in range(4):
        service.add(f"https://example.com/{index}.bin", kind="file")

    debut = time.monotonic()
    resume = service.run()
    duree = time.monotonic() - debut

    assert resume.completed == 4
    assert etat["maximum"] == 2
    # 4 travaux de 0,25 s avec 2 places : environ 0,5 s, jamais 0,25 s.
    assert duree >= 0.45
    assert len(list((tmp_path / "downloads").glob("fichier*.bin"))) == 4


def test_max_parallel_invalide(tmp_path: Path) -> None:
    service = make_service(tmp_path)
    with pytest.raises(QueueError):
        service.run(max_parallel=0)


def test_pause_immediate_d_un_travail_en_attente(tmp_path: Path) -> None:
    service = make_service(tmp_path, {"file": telechargement_immediat})
    job = service.add("https://example.com/fichier.bin", kind="file")

    actions = service.pause(job.id)
    assert actions[0][0] == "paused"
    assert service.db.get_job(job.id).status == "paused"
    assert service.pause(job.id) == []

    resume = service.run()
    assert resume.completed == 0
    assert service.db.get_job(job.id).status == "paused"

    actions = service.resume(job.id)
    assert actions[0][0] == "queued"
    assert service.run().completed == 1


def test_pause_active_conserve_le_partiel_puis_reprend(tmp_path: Path) -> None:
    debut = threading.Event()

    def faux_bloque(job, work_dir, tools, should_stop, on_progress):
        (work_dir / "partiel.bin").write_bytes(b"debut")
        on_progress(30.0)
        debut.set()
        while not should_stop():
            time.sleep(0.01)
        raise DownloadStopped()

    service = make_service(tmp_path, {"file": faux_bloque})
    job = service.add("https://example.com/fichier.bin", kind="file")
    resultats: dict[str, object] = {}
    evenements: list[str] = []

    fil = threading.Thread(
        target=lambda: resultats.setdefault("resume", service.run(max_parallel=1, on_event=evenements.append)),
        daemon=True,
    )
    fil.start()
    assert debut.wait(5), "Le faux téléchargement n'a pas démarré."
    actions = service.pause(job.id)
    assert actions[0][0] == "pause_requested"
    fil.join(timeout=10)
    assert not fil.is_alive()

    resume = resultats["resume"]
    assert resume.paused == 1
    en_pause = service.db.get_job(job.id)
    assert en_pause.status == "paused"
    assert en_pause.pause_requested is False
    assert en_pause.progress == 30.0
    assert (en_pause.work_dir / "partiel.bin").read_bytes() == b"debut"
    assert not (tmp_path / "downloads" / "partiel.bin").exists()

    vu_partiel: list[bytes] = []

    def faux_reprise(job, work_dir, tools, should_stop, on_progress):
        vu_partiel.append((work_dir / "partiel.bin").read_bytes())
        (work_dir / "partiel.bin").rename(work_dir / "final.bin")
        on_progress(100.0)

    service.downloaders = {"file": faux_reprise}
    assert service.resume(job.id)[0][0] == "queued"
    resume2 = service.run(max_parallel=1)
    assert resume2.completed == 1
    assert vu_partiel == [b"debut"]
    fini = service.db.get_job(job.id)
    assert fini.status == "completed"
    assert (tmp_path / "downloads" / "final.bin").read_bytes() == b"debut"
    assert not fini.work_dir.exists()


def test_annulation_active_supprime_le_partiel(tmp_path: Path) -> None:
    debut = threading.Event()

    def faux_bloque(job, work_dir, tools, should_stop, on_progress):
        (work_dir / "partiel.bin").write_bytes(b"debut")
        debut.set()
        while not should_stop():
            time.sleep(0.01)
        raise DownloadStopped()

    service = make_service(tmp_path, {"file": faux_bloque})
    job = service.add("https://example.com/fichier.bin", kind="file")
    resultats: dict[str, object] = {}
    fil = threading.Thread(target=lambda: resultats.setdefault("resume", service.run(max_parallel=1)), daemon=True)
    fil.start()
    assert debut.wait(5)
    actions = service.cancel(job.id)
    assert actions[0][0] == "cancel_requested"
    fil.join(timeout=10)
    assert not fil.is_alive()

    assert resultats["resume"].cancelled == 1
    annule = service.db.get_job(job.id)
    assert annule.status == "cancelled"
    assert annule.cancel_requested is False
    assert not annule.work_dir.exists()
    assert not (tmp_path / "downloads" / "fichier.bin").exists()


def test_annulation_immediate_supprime_le_dossier_de_travail(tmp_path: Path) -> None:
    service = make_service(tmp_path)
    job = service.add("https://example.com/fichier.bin", kind="file")
    job.work_dir.mkdir(parents=True)
    (job.work_dir / "partiel.bin.part").write_bytes(b"x")

    actions = service.cancel(job.id)
    assert actions[0][0] == "cancelled"
    assert service.db.get_job(job.id).status == "cancelled"
    assert not job.work_dir.exists()


def test_erreur_puis_nouvel_essai(tmp_path: Path) -> None:
    def faux_echec(job, work_dir, tools, should_stop, on_progress):
        (work_dir / "final.bin.part").write_bytes(b"partiel")
        raise DownloadError("panne simulée")

    service = make_service(tmp_path, {"file": faux_echec})
    job = service.add("https://example.com/fichier.bin", kind="file")
    resume = service.run()
    assert resume.errors == 1
    en_erreur = service.db.get_job(job.id)
    assert en_erreur.status == "error"
    assert "panne simulée" in en_erreur.error
    assert (en_erreur.work_dir / "final.bin.part").is_file()
    historique = service.history()
    assert [item.id for item in historique] == [job.id]
    assert historique[0].status == "error"

    vu_partiel: list[bool] = []

    def faux_succes(job, work_dir, tools, should_stop, on_progress):
        vu_partiel.append((work_dir / "final.bin.part").is_file())
        (work_dir / "final.bin").write_bytes(b"complet")
        on_progress(100.0)

    service.downloaders = {"file": faux_succes}
    actions = service.retry(job.id)
    assert actions[0][0] == "queued"
    resume2 = service.run()
    assert resume2.completed == 1
    assert vu_partiel == [True]
    fini = service.db.get_job(job.id)
    assert fini.status == "completed"
    assert fini.error is None
    assert [p.name for p in (tmp_path / "downloads").iterdir()] == ["final.bin"]
    assert not fini.work_dir.exists()
    assert service.history()[0].status == "completed"


def test_arret_brutal_puis_reprise_au_redemarrage(tmp_path: Path) -> None:
    service = make_service(tmp_path, {"file": telechargement_immediat})
    job = service.add("https://example.com/fichier.bin", kind="file")

    # Simule un moteur tué en plein téléchargement (aucune fin enregistrée).
    pris = service.db.claim_next()
    assert pris is not None and pris.id == job.id
    pris.work_dir.mkdir(parents=True)
    (pris.work_dir / "fichier.bin.part").write_bytes(b"debut")

    vu_partiel: list[bytes] = []

    def faux_reprise(job, work_dir, tools, should_stop, on_progress):
        vu_partiel.append((work_dir / "fichier.bin.part").read_bytes())
        (work_dir / "fichier.bin").write_bytes(b"debut+suite")
        on_progress(100.0)

    service_redemarre = make_service(tmp_path, {"file": faux_reprise})
    evenements: list[str] = []
    resume = service_redemarre.run(max_parallel=1, on_event=evenements.append)

    assert resume.completed == 1
    assert vu_partiel == [b"debut"]
    fini = service_redemarre.db.get_job(job.id)
    assert fini.status == "completed"
    assert fini.attempts == 2
    assert (tmp_path / "downloads" / "fichier.bin").read_bytes() == b"debut+suite"
    assert any("Reprise après interruption" in ligne for ligne in evenements)


def test_recuperation_d_une_annulation_demandee_avant_arret(tmp_path: Path) -> None:
    service = make_service(tmp_path)
    job = service.add("https://example.com/fichier.bin", kind="file")
    service.db.claim_next()
    service.cancel(job.id)
    job.work_dir.mkdir(parents=True)
    (job.work_dir / "partiel.bin").write_bytes(b"x")

    service2 = make_service(tmp_path, {"file": telechargement_immediat})
    resume = service2.run()
    assert resume.cancelled == 0
    assert resume.completed == 0
    assert service2.db.get_job(job.id).status == "cancelled"
    assert not job.work_dir.exists()


def test_suppression_conserve_les_fichiers_et_refuse_un_travail_en_cours(tmp_path: Path) -> None:
    service = make_service(tmp_path, {"file": telechargement_immediat})
    job = service.add("https://example.com/fichier.bin", kind="file")
    service.run()
    sortie = tmp_path / "downloads" / "fichier.bin"
    assert sortie.is_file()

    actions = service.remove(job.id)
    assert actions[0][0] == "removed"
    assert service.db.get_job(job.id) is None
    assert sortie.read_bytes() == job.url.encode("utf-8")

    autre = service.add("https://example.com/autre.bin", kind="file", dest_dir=tmp_path / "autre")
    service.db.claim_next()
    actions = service.remove(autre.id)
    assert actions[0][0] == "busy"
    assert service.db.get_job(autre.id).status == "downloading"


def test_cible_all_et_cible_invalide(tmp_path: Path) -> None:
    service = make_service(tmp_path)
    j1 = service.add("https://example.com/1.bin", kind="file")
    j2 = service.add("https://example.com/2.bin", kind="file")

    actions = service.pause("all")
    assert {job.id for _, job in actions} == {j1.id, j2.id}
    assert service.db.get_job(j1.id).status == "paused"
    assert service.db.get_job(j2.id).status == "paused"

    with pytest.raises(QueueError, match="introuvable"):
        service.pause(999)
    with pytest.raises(QueueError, match="Cible invalide"):
        service.pause("abc")


def test_un_seul_moteur_par_dossier_de_donnees(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    racine = Path(__file__).resolve().parents[1]
    script = (
        "import sys, time\n"
        "from pathlib import Path\n"
        "from app.queue import EngineLock\n"
        "verrou = EngineLock(Path(sys.argv[1]))\n"
        "verrou.acquire()\n"
        "print('locked', flush=True)\n"
        "time.sleep(20)\n"
    )
    processus = subprocess.Popen(
        [sys.executable, "-c", script, str(data_dir / ".engine.lock")],
        cwd=racine,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        ligne = processus.stdout.readline()
        assert ligne.strip() == "locked", processus.stderr.read()
        service = make_service(tmp_path, {"file": telechargement_immediat})
        with pytest.raises(QueueError, match="autre moteur"):
            service.run()
    finally:
        processus.kill()
        processus.wait(timeout=10)


def test_stop_note_est_un_texte_d_aide(tmp_path: Path) -> None:
    note = make_service(tmp_path).stop_note()
    assert "Ctrl+C" in note
