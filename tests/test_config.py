"""Tests de la configuration."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.config import Config, default_data_dir, ensure_config_file, load_config, save_config, validate_max_parallel
from app.errors import QueueError


def test_default_data_dir_suit_la_variable_d_environnement(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GRABPOOL_DATA_DIR", raising=False)
    assert default_data_dir() == (Path.home() / ".grabpool").resolve()

    dossier = tmp_path / "mes-donnees"
    monkeypatch.setenv("GRABPOOL_DATA_DIR", str(dossier))
    assert default_data_dir() == dossier.resolve()


def test_load_config_absent_retourne_les_valeurs_par_defaut(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    config = load_config(data_dir)
    assert config.download_dir == (data_dir / "downloads").resolve()
    assert config.max_parallel == 2
    assert not (data_dir / "config.json").exists()


def test_ensure_config_file_cree_le_fichier(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    config = ensure_config_file(data_dir)
    chemin = data_dir / "config.json"
    assert chemin.is_file()
    assert config == load_config(data_dir)
    contenu = chemin.read_text(encoding="utf-8")
    assert '"max_parallel": 2' in contenu


def test_save_et_load_config(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    destination = tmp_path / "mes téléchargements"
    config = Config(download_dir=destination, max_parallel=4)
    save_config(data_dir, config)
    relue = load_config(data_dir)
    assert relue.download_dir == destination.resolve()
    assert relue.max_parallel == 4


def test_dossier_relatif_resolu_dans_le_dossier_de_donnees(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "config.json").write_text('{"download_dir": "mes-fichiers", "max_parallel": 3}', encoding="utf-8")
    config = load_config(data_dir)
    assert config.download_dir == (data_dir / "mes-fichiers").resolve()
    assert config.max_parallel == 3


@pytest.mark.parametrize("contenu", ["{pas du json", "[]", '"texte"', ""])
def test_config_abimee_retourne_les_valeurs_par_defaut(tmp_path: Path, contenu: str) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "config.json").write_text(contenu, encoding="utf-8")
    config = load_config(data_dir)
    assert config.download_dir == (data_dir / "downloads").resolve()
    assert config.max_parallel == 2


@pytest.mark.parametrize("valeur", [0, -1, "deux", True, None])
def test_max_parallel_invalide_dans_le_fichier(tmp_path: Path, valeur: object) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "config.json").write_text(f'{{"max_parallel": {valeur!r}}}'.replace("'", '"'), encoding="utf-8")
    assert load_config(data_dir).max_parallel == 2


@pytest.mark.parametrize("valeur", [0, -2, True, "3"])
def test_validate_max_parallel_refuse_les_valeurs_invalides(valeur: object) -> None:
    with pytest.raises(QueueError):
        validate_max_parallel(valeur)  # type: ignore[arg-type]


def test_validate_max_parallel_accepte_un_positif() -> None:
    assert validate_max_parallel(1) == 1
    assert validate_max_parallel(8) == 8


def test_save_config_refuse_un_parallelisme_invalide(tmp_path: Path) -> None:
    with pytest.raises(QueueError):
        save_config(tmp_path, Config(download_dir=tmp_path / "dl", max_parallel=0))
