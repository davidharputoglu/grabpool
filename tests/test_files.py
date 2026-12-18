"""Tests du téléchargeur de fichiers directs (aria2c)."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.downloaders import files
from app.downloaders.common import ProcessResult
from app.errors import DownloadError, DownloadStopped
from tests.factories import FakeTools, make_job


def test_build_command_reprise_et_connexions_multiples(tmp_path: Path) -> None:
    job = make_job(kind="file", url="https://example.com/gros-fichier.iso")
    commande = files.build_command(job, tmp_path, ["aria2c"])
    assert commande[:3] == ["aria2c", "--dir", str(tmp_path)]
    assert "--continue=true" in commande
    assert "--split=4" in commande
    assert "--max-connection-per-server=4" in commande
    assert "--min-split-size=1M" in commande
    assert "--auto-file-renaming=false" in commande
    assert "--allow-overwrite=false" in commande
    assert commande[-2:] == ["--", job.url]


def test_download_succes_et_progression(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    captures: dict[str, object] = {}

    def faux_run(commande, *, cwd=None, should_stop=None, on_line=None, env=None):
        captures["commande"] = list(commande)
        assert on_line is not None
        on_line("[#abc 1.0MiB/4.0MiB(25%) CN:4 DL:1MiB]")
        on_line("[#abc 2.0MiB/4.0MiB(50%) CN:4 DL:1MiB]")
        return ProcessResult(returncode=0, stopped=False, output_tail=())

    monkeypatch.setattr(files, "run_process", faux_run)
    travail = tmp_path / "work"
    job = make_job(kind="file", url="https://example.com/fichier.bin")
    progres: list[float] = []
    files.download(job, travail, FakeTools(), lambda: False, progres.append)

    assert captures["commande"] == files.build_command(job, travail, ["aria2c"])
    assert progres == [25.0, 50.0]


def test_download_arret_demande(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        files,
        "run_process",
        lambda *a, **k: ProcessResult(returncode=7, stopped=True, output_tail=()),
    )
    with pytest.raises(DownloadStopped):
        files.download(make_job(kind="file"), tmp_path, FakeTools(), lambda: False, lambda _p: None)


def test_download_echec(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        files,
        "run_process",
        lambda *a, **k: ProcessResult(returncode=3, stopped=False, output_tail=("Erreur 404",)),
    )
    with pytest.raises(DownloadError, match="aria2c a échoué") as erreur:
        files.download(make_job(kind="file"), tmp_path, FakeTools(), lambda: False, lambda _p: None)
    assert "Erreur 404" in str(erreur.value)
