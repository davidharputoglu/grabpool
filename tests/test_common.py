"""Tests des outils communs : résolution des binaires, processus, déplacement."""

from __future__ import annotations

import os
import shutil
import sys
import threading
import time
from pathlib import Path

import pytest

from app.downloaders.common import (
    ProgressThrottle,
    ProcessResult,
    ToolResolver,
    failure_message,
    is_temp_file,
    move_outputs,
    parse_percent,
    run_process,
    tool_platform,
)
from app.errors import DownloadError, ToolNotFound


def test_tool_platform_contient_un_tiret() -> None:
    assert "-" in tool_platform()


def test_override_en_liste() -> None:
    resolver = ToolResolver(overrides={"aria2c": [sys.executable, "-c", "pass"]})
    assert resolver.resolve("aria2c") == [sys.executable, "-c", "pass"]


def test_override_chemin_de_fichier() -> None:
    resolver = ToolResolver(overrides={"ffmpeg": sys.executable})
    assert Path(resolver.resolve("ffmpeg")[0]) == Path(sys.executable)


def test_variable_d_environnement(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GRABPOOL_ARIA2C", raising=False)
    monkeypatch.setenv("GRABPOOL_ARIA2C", str(sys.executable))
    assert Path(ToolResolver(tmp_path).resolve("aria2c")[0]) == Path(sys.executable)


def test_override_invalide_donne_un_message_clair(tmp_path: Path) -> None:
    resolver = ToolResolver(overrides={"ffmpeg": str(tmp_path / "absent-ffmpeg")})
    with pytest.raises(ToolNotFound, match="GRABPOOL_FFMPEG"):
        resolver.resolve("ffmpeg")


def test_binaire_dans_tools_par_plateforme(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GRABPOOL_ARIA2C", raising=False)
    dossier = tmp_path / "tools" / tool_platform()
    dossier.mkdir(parents=True)
    nom = "aria2c.exe" if os.name == "nt" else "aria2c"
    binaire = dossier / nom
    binaire.write_bytes(b"faux binaire")
    if os.name != "nt":
        binaire.chmod(0o755)
    resolver = ToolResolver(tmp_path)
    commande = resolver.resolve("aria2c")
    assert Path(commande[0]) == binaire.resolve()


def test_outil_introuvable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GRABPOOL_ARIA2C", raising=False)
    monkeypatch.setattr(shutil, "which", lambda _nom: None)
    with pytest.raises(ToolNotFound, match="GRABPOOL_ARIA2C"):
        ToolResolver(tmp_path).resolve("aria2c")


def test_outil_inconnu() -> None:
    with pytest.raises(ToolNotFound, match="Outil inconnu"):
        ToolResolver().resolve("wget")


def test_outil_embarque_en_mode_fige(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import importlib.util

    faux_exe = tmp_path / "Grabpool.exe"
    faux_exe.write_bytes(b"")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(faux_exe))
    monkeypatch.setattr(shutil, "which", lambda _nom: None)
    monkeypatch.setattr(importlib.util, "find_spec", lambda _nom: object())
    resolver = ToolResolver(tmp_path / "data")
    assert resolver.resolve("yt-dlp") == [str(faux_exe), "--tool", "yt_dlp"]
    assert resolver.resolve("gallery-dl") == [str(faux_exe), "--tool", "gallery_dl"]


def test_mode_outil_inconnu(capsys: pytest.CaptureFixture[str]) -> None:
    from app.main import main

    assert main(["--tool", "inconnu"]) == 2
    assert "inconnu" in capsys.readouterr().err


def test_run_process_lit_stdout_et_stderr_melanges() -> None:
    lignes: list[str] = []
    resultat = run_process(
        [sys.executable, "-c", "import sys; print('un'); print('deux', file=sys.stderr)"],
        on_line=lignes.append,
    )
    assert resultat.returncode == 0
    assert resultat.stopped is False
    assert "un" in lignes
    assert "deux" in lignes


def test_run_process_code_retour_non_nul() -> None:
    resultat = run_process([sys.executable, "-c", "import sys; print('boum'); sys.exit(3)"])
    assert resultat.returncode == 3
    assert resultat.stopped is False
    message = failure_message("Outil en échec", resultat)
    assert "code 3" in message
    assert "boum" in message


def test_run_process_arret_demande() -> None:
    arret = threading.Event()

    def lire(ligne: str) -> None:
        if "ready" in ligne:
            arret.set()

    debut = time.monotonic()
    resultat = run_process(
        [sys.executable, "-c", "import time; print('ready', flush=True); time.sleep(30)"],
        should_stop=arret.is_set,
        on_line=lire,
    )
    assert resultat.stopped is True
    assert resultat.returncode != 0
    assert time.monotonic() - debut < 10


def test_run_process_commande_introuvable(tmp_path: Path) -> None:
    with pytest.raises(DownloadError, match="Impossible de lancer"):
        run_process([str(tmp_path / "outil-absent.exe")])


def test_move_outputs_deplace_et_ignore_les_partiels(tmp_path: Path) -> None:
    travail = tmp_path / "work"
    destination = tmp_path / "dest"
    (travail / "sous").mkdir(parents=True)
    (travail / "final.txt").write_text("fini", encoding="utf-8")
    (travail / "sous" / "image.png").write_bytes(b"png")
    (travail / "gros.part").write_bytes(b"partiel")
    (travail / "gros.aria2").write_text("controle", encoding="utf-8")
    (travail / "frag.part-Frag1").write_bytes(b"fragment")
    (travail / "archive.cbz.tmp").write_bytes(b"tmp")
    destination.mkdir()
    (destination / "final.txt").write_text("ancien", encoding="utf-8")

    produits = move_outputs(travail, destination)

    noms = sorted(p.relative_to(destination).as_posix() for p in produits)
    assert noms == ["final (1).txt", "sous/image.png"]
    assert (destination / "final.txt").read_text(encoding="utf-8") == "ancien"
    assert (destination / "final (1).txt").read_text(encoding="utf-8") == "fini"
    assert not (destination / "gros.part").exists()
    assert not (destination / "gros.aria2").exists()


def test_move_outputs_sans_fichier_leve_une_erreur(tmp_path: Path) -> None:
    travail = tmp_path / "work"
    travail.mkdir()
    with pytest.raises(DownloadError, match="aucun fichier"):
        move_outputs(travail, tmp_path / "dest")


def test_move_outputs_dossier_absent(tmp_path: Path) -> None:
    with pytest.raises(DownloadError, match="introuvable"):
        move_outputs(tmp_path / "absent", tmp_path / "dest")


def test_is_temp_file() -> None:
    for nom in ("a.part", "a.ytdl", "a.aria2", "a.tmp", "a.part-Frag3", "a.PART"):
        assert is_temp_file(Path(nom)), nom
    for nom in ("film.mp4", "archive.cbz", "partie.txt"):
        assert not is_temp_file(Path(nom)), nom


def test_parse_percent() -> None:
    import re

    motif = re.compile(r"\((\d+(?:\.\d+)?)%\)")
    assert parse_percent("[#1 1MiB/10MiB(12%) CN:4]", motif) == 12.0
    assert parse_percent("(99.5%)", motif) == 99.5
    assert parse_percent("aucun pourcentage", motif) is None


def test_progress_throttle_limite_les_appels() -> None:
    valeurs: list[float] = []
    progression = ProgressThrottle(valeurs.append, min_delta=1.0, min_interval=10.0)
    progression.update(10.04)
    progression.update(10.2)
    progression.update(10.6)
    progression.update(11.2)
    assert valeurs == [10.0, 11.2]
    progression.update(150.0)
    assert valeurs[-1] == 100.0


def test_process_result_est_immuable() -> None:
    resultat = ProcessResult(returncode=0, stopped=False, output_tail=())
    with pytest.raises(Exception):
        resultat.returncode = 1  # type: ignore[misc]
