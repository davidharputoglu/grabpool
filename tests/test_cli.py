"""Tests de la ligne de commande (sans réseau)."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.cli import main
from app.config import load_config
from app.db import Database


def _base(tmp_path: Path) -> list[str]:
    return ["--data-dir", str(tmp_path / "data")]


def test_add_plusieurs_liens_et_status(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = main(
        [
            *_base(tmp_path),
            "add",
            "https://youtu.be/abc123",
            "https://example.com/photo.jpg",
            "https://example.com/fichier.zip",
            "--no-group",
        ]
    )
    assert code == 0
    sortie = capsys.readouterr().out
    assert "Ajouté #1 [video] https://youtu.be/abc123 (groupe : non)" in sortie
    assert "Ajouté #2 [images] https://example.com/photo.jpg (cbz : oui)" in sortie
    assert "Ajouté #3 [file] https://example.com/fichier.zip" in sortie

    base = Database(tmp_path / "data")
    jobs = base.list_jobs()
    assert [job.kind for job in jobs] == ["video", "images", "file"]
    assert jobs[1].make_cbz is True

    code = main([*_base(tmp_path), "status"])
    assert code == 0
    sortie = capsys.readouterr().out
    assert "en attente" in sortie
    assert "vidéo" in sortie
    assert "images" in sortie
    assert "fichier" in sortie


def test_options_et_data_dir_apres_sous_commande(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    destination = tmp_path / "mes telechargements"
    code = main(
        [
            "add",
            "https://www.youtube.com/watch?v=abc123",
            "--type",
            "music",
            "--audio-format",
            "opus",
            "--quality",
            "audio",
            "--group",
            "--data-dir",
            str(tmp_path / "data"),
            "--dir",
            str(destination),
        ]
    )
    assert code == 0
    assert "groupe : oui" in capsys.readouterr().out
    job = Database(tmp_path / "data").get_job(1)
    assert job is not None
    assert job.kind == "music"
    assert job.quality == "audio"
    assert job.audio_format == "opus"
    assert job.group_requested is True
    assert job.dest_dir == destination.resolve()


def test_actions_pause_reprise_annulation_essai_suppression(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    base_cmd = _base(tmp_path)
    assert main([*base_cmd, "add", "https://example.com/fichier.bin", "--type", "file"]) == 0
    capsys.readouterr()

    assert main([*base_cmd, "pause", "1"]) == 0
    assert "En pause : #1" in capsys.readouterr().out
    assert main([*base_cmd, "status"]) == 0
    assert "en pause" in capsys.readouterr().out

    assert main([*base_cmd, "resume", "1"]) == 0
    assert "Remis en attente : #1" in capsys.readouterr().out

    assert main([*base_cmd, "cancel", "1"]) == 0
    assert "Annulé : #1" in capsys.readouterr().out
    assert main([*base_cmd, "history"]) == 0
    assert "annulé" in capsys.readouterr().out

    assert main([*base_cmd, "retry", "1"]) == 0
    assert "Remis en attente : #1" in capsys.readouterr().out
    assert main([*base_cmd, "remove", "1"]) == 0
    assert "Retiré" in capsys.readouterr().out
    assert main([*base_cmd, "status"]) == 0
    assert "Aucun téléchargement" in capsys.readouterr().out
    assert Database(tmp_path / "data").get_job(1) is None


def test_action_sans_changement(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    base_cmd = _base(tmp_path)
    assert main([*base_cmd, "add", "https://example.com/fichier.bin", "--type", "file"]) == 0
    capsys.readouterr()
    assert main([*base_cmd, "pause", "1"]) == 0
    capsys.readouterr()
    assert main([*base_cmd, "pause", "1"]) == 0
    assert "Aucun changement" in capsys.readouterr().out


def test_add_lien_invalide_continue_avec_les_autres(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = main(
        [
            *_base(tmp_path),
            "add",
            "magnet:?xt=urn:btih:123",
            "https://example.com/bon.bin",
            "--type",
            "file",
        ]
    )
    assert code == 1
    capture = capsys.readouterr()
    assert "Ajouté #1 [file]" in capture.out
    assert "torrent" in capture.err
    assert len(Database(tmp_path / "data").list_jobs()) == 1


def test_add_qualite_invalide(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as erreur:
        main([*_base(tmp_path), "add", "https://example.com/a.bin", "--quality", "4k"])
    assert erreur.value.code == 2
    assert "invalid choice" in capsys.readouterr().err


def test_config_afficher_et_modifier(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    base_cmd = _base(tmp_path)
    destination = tmp_path / "destination"
    assert main([*base_cmd, "config", "--download-dir", str(destination), "--max-parallel", "3"]) == 0
    sortie = capsys.readouterr().out
    assert "Configuration enregistrée" in sortie
    assert str(destination.resolve()) in sortie
    assert "parallèle : 3" in sortie

    config = load_config(tmp_path / "data")
    assert config.download_dir == destination.resolve()
    assert config.max_parallel == 3

    assert main([*base_cmd, "config"]) == 0
    sortie = capsys.readouterr().out
    assert str(destination.resolve()) in sortie
    assert "parallèle : 3" in sortie

    assert main([*base_cmd, "config", "--max-parallel", "0"]) == 1
    capture = capsys.readouterr()
    assert "Erreur" in capture.err
    assert load_config(tmp_path / "data").max_parallel == 3


def test_run_file_vide(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([*_base(tmp_path), "run"]) == 0
    sortie = capsys.readouterr().out
    assert "File terminée : 0 terminé(s), 0 erreur(s), 0 en pause, 0 annulé(s)." in sortie


def test_run_limite_invalide(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([*_base(tmp_path), "run", "--max-parallel", "0"]) == 1
    assert "Erreur" in capsys.readouterr().err


def test_historique_vide(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([*_base(tmp_path), "history"]) == 0
    assert "Aucun historique" in capsys.readouterr().out
