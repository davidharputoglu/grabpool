"""Tests de la base SQLite : ajout, réclamation, pause, reprise, historique."""

from __future__ import annotations

from pathlib import Path

from app.db import ACTIVE_STATUSES, Database, Job


def _db(tmp_path: Path) -> Database:
    base = Database(tmp_path / "data")
    base.initialize()
    return base


def _ajouter(base: Database, url: str = "https://example.com/fichier.bin", kind: str = "file", **changes: object) -> Job:
    valeurs: dict[str, object] = {
        "url": url,
        "kind": kind,
        "quality": "best",
        "group_requested": False,
        "audio_format": "mp3",
        "make_cbz": False,
        "dest_dir": base.data_dir / "downloads",
    }
    valeurs.update(changes)
    return base.add_job(**valeurs)  # type: ignore[arg-type]


def test_ajout_cree_un_travail_en_attente(tmp_path: Path) -> None:
    base = _db(tmp_path)
    job = _ajouter(base, dest_dir=base.data_dir / "downloads")
    assert job.id == 1
    assert job.status == "queued"
    assert job.progress == 0.0
    assert job.attempts == 0
    assert job.work_dir == base.data_dir / "tmp" / "job-1"
    assert job.outputs == ()
    assert base.get_job(1) == job
    assert base.get_job(999) is None


def test_reclamation_fifo_et_fin_terminee(tmp_path: Path) -> None:
    base = _db(tmp_path)
    _ajouter(base, url="https://example.com/un.bin")
    _ajouter(base, url="https://example.com/deux.bin")

    premier = base.claim_next()
    assert premier is not None
    assert premier.id == 1
    assert premier.status == "downloading"
    assert premier.attempts == 1
    assert premier.started_at is not None

    base.update_progress(1, 42.5)
    assert base.get_job(1).progress == 42.5
    base.update_progress(1, 150)
    assert base.get_job(1).progress == 100.0
    base.update_progress(1, -5)
    assert base.get_job(1).progress == 0.0

    sortie = base.data_dir / "downloads" / "un.bin"
    terminee = base.finish_completed(1, [sortie])
    assert terminee is not None
    assert terminee.status == "completed"
    assert terminee.progress == 100.0
    assert terminee.finished_at is not None
    assert terminee.outputs == (str(sortie),)

    second = base.claim_next()
    assert second is not None
    assert second.id == 2
    assert base.claim_next() is None


def test_progression_ignoree_si_pas_en_cours(tmp_path: Path) -> None:
    base = _db(tmp_path)
    job = _ajouter(base)
    base.update_progress(job.id, 55)
    assert base.get_job(job.id).progress == 0.0


def test_pause_immediate_puis_reprise(tmp_path: Path) -> None:
    base = _db(tmp_path)
    job = _ajouter(base)
    action, modifie = base.pause_job(job.id)
    assert action == "paused"
    assert modifie.status == "paused"
    assert base.claim_next() is None
    assert base.pause_job(job.id)[0] == "noop"

    action, modifie = base.resume_job(job.id)
    assert action == "queued"
    assert modifie.status == "queued"
    assert base.resume_job(job.id)[0] == "noop"
    assert base.claim_next() is not None


def test_pause_pendant_le_telechargement(tmp_path: Path) -> None:
    base = _db(tmp_path)
    job = _ajouter(base)
    base.claim_next()

    action, modifie = base.pause_job(job.id)
    assert action == "pause_requested"
    assert modifie.status == "downloading"
    assert modifie.pause_requested is True
    assert base.stop_requested(job.id) is True
    assert base.pause_job(job.id)[0] == "noop"

    # Répondre « resume » avant l'arrêt effectif annule la pause.
    action, modifie = base.resume_job(job.id)
    assert action == "pause_cancelled"
    assert modifie.pause_requested is False
    assert base.stop_requested(job.id) is False

    base.pause_job(job.id)
    pause = base.finish_paused(job.id)
    assert pause.status == "paused"
    assert pause.pause_requested is False
    assert base.claim_next() is None

    base.resume_job(job.id)
    repris = base.claim_next()
    assert repris is not None
    assert repris.attempts == 2


def test_annulation_immediate_et_pendant_le_telechargement(tmp_path: Path) -> None:
    base = _db(tmp_path)
    job = _ajouter(base)
    base.claim_next()

    action, modifie = base.cancel_job(job.id)
    assert action == "cancel_requested"
    assert modifie.cancel_requested is True
    assert base.stop_requested(job.id) is True
    assert base.cancel_job(job.id)[0] == "noop"

    annule = base.finish_cancelled(job.id)
    assert annule.status == "cancelled"
    assert annule.cancel_requested is False
    assert annule.finished_at is not None

    autre = _ajouter(base)
    action, modifie = base.cancel_job(autre.id)
    assert action == "cancelled"
    assert modifie.status == "cancelled"


def test_effacer_pause_au_profit_annulation(tmp_path: Path) -> None:
    base = _db(tmp_path)
    job = _ajouter(base)
    base.claim_next()
    base.pause_job(job.id)
    action, modifie = base.cancel_job(job.id)
    assert action == "cancel_requested"
    assert modifie.cancel_requested is True
    assert modifie.pause_requested is False


def test_erreur_puis_nouvel_essai(tmp_path: Path) -> None:
    base = _db(tmp_path)
    job = _ajouter(base)
    base.claim_next()
    base.update_progress(job.id, 30)
    en_erreur = base.finish_error(job.id, "panne réseau")
    assert en_erreur.status == "error"
    assert en_erreur.error == "panne réseau"
    assert en_erreur.finished_at is not None
    assert base.resume_job(job.id)[0] == "noop"
    assert base.pause_job(job.id)[0] == "noop"

    action, modifie = base.retry_job(job.id)
    assert action == "queued"
    assert modifie.status == "queued"
    assert modifie.error is None
    assert modifie.progress == 0.0
    assert modifie.finished_at is None
    assert modifie.attempts == 1
    repris = base.claim_next()
    assert repris.attempts == 2


def test_retry_depuis_annule(tmp_path: Path) -> None:
    base = _db(tmp_path)
    job = _ajouter(base)
    base.cancel_job(job.id)
    action, modifie = base.retry_job(job.id)
    assert action == "queued"
    assert modifie.status == "queued"


def test_suppression_refusee_pendant_le_telechargement(tmp_path: Path) -> None:
    base = _db(tmp_path)
    job = _ajouter(base)
    base.claim_next()
    action, modifie = base.delete_job(job.id)
    assert action == "busy"
    assert modifie.status == "downloading"
    assert base.get_job(job.id) is not None

    base.finish_paused(job.id)
    action, modifie = base.delete_job(job.id)
    assert action == "removed"
    assert modifie.id == job.id
    assert base.get_job(job.id) is None
    assert base.delete_job(job.id)[0] == "missing"


def test_finitions_ignorees_si_etat_incompatible(tmp_path: Path) -> None:
    base = _db(tmp_path)
    job = _ajouter(base)
    # Queued : aucune fin ne doit s'appliquer.
    assert base.finish_completed(job.id, []).status == "queued"
    assert base.finish_error(job.id, "x").status == "queued"
    assert base.finish_paused(job.id).status == "queued"
    assert base.finish_cancelled(job.id).status == "queued"
    assert base.finish_completed(999, []) is None


def test_reprise_apres_arret_brutal(tmp_path: Path) -> None:
    base = _db(tmp_path)
    # 1 : en cours normal -> retour en attente.
    j1 = _ajouter(base, url="https://example.com/1.bin")
    # 2 : pause demandée avant l'arrêt -> en pause.
    j2 = _ajouter(base, url="https://example.com/2.bin")
    # 3 : annulation demandée avant l'arrêt -> annulé.
    j3 = _ajouter(base, url="https://example.com/3.bin")
    # 4 : en attente, ne change pas.
    j4 = _ajouter(base, url="https://example.com/4.bin")
    base.claim_next()
    base.claim_next()
    base.claim_next()
    base.update_progress(j1.id, 60)
    base.pause_job(j2.id)
    base.cancel_job(j3.id)

    modifies = base.recover_interrupted()
    assert [job.id for job in modifies] == [j1.id, j2.id, j3.id]
    assert base.get_job(j1.id).status == "queued"
    assert base.get_job(j1.id).progress == 0.0
    assert base.get_job(j1.id).pause_requested is False
    assert base.get_job(j2.id).status == "paused"
    assert base.get_job(j2.id).pause_requested is False
    annule = base.get_job(j3.id)
    assert annule.status == "cancelled"
    assert annule.cancel_requested is False
    assert annule.finished_at is not None
    assert base.get_job(j4.id).status == "queued"

    # Un second passage ne change rien.
    assert base.recover_interrupted() == []


def test_recover_nettoie_les_drapeaux_hors_telechargement(tmp_path: Path) -> None:
    base = _db(tmp_path)
    job = _ajouter(base)
    # État incohérent simulé : drapeau de pause sur un travail en attente.
    with base._transaction() as conn:
        conn.execute("UPDATE jobs SET pause_requested = 1 WHERE id = ?", (job.id,))
    assert base.claim_next() is None
    base.recover_interrupted()
    assert base.get_job(job.id).pause_requested is False
    assert base.claim_next() is not None


def test_list_jobs_et_historique(tmp_path: Path) -> None:
    base = _db(tmp_path)
    j1 = _ajouter(base, url="https://example.com/1.bin")
    j2 = _ajouter(base, url="https://example.com/2.bin")
    j3 = _ajouter(base, url="https://example.com/3.bin")
    j4 = _ajouter(base, url="https://example.com/4.bin")
    base.claim_next()  # j1
    base.finish_completed(j1.id, [base.data_dir / "1.bin"])
    base.claim_next()  # j2
    base.finish_error(j2.id, "échec")
    base.cancel_job(j3.id)

    assert [job.id for job in base.list_jobs()] == [j1.id, j2.id, j3.id, j4.id]
    assert [job.id for job in base.list_jobs(ACTIVE_STATUSES)] == [j4.id]
    assert base.list_jobs([]) == []

    historique = base.history()
    assert {job.id for job in historique} == {j1.id, j2.id, j3.id}
    assert base.history(limit=2) == historique[:2]
    assert [job.status for job in base.history()] != []
