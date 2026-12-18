"""Tests du téléchargeur d'images : gallery-dl et création du .cbz."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from app.downloaders import images
from app.downloaders.common import ProcessResult
from app.errors import DownloadError, DownloadStopped
from tests.factories import FakeTools, make_job


def test_natural_key_trie_les_numeros() -> None:
    noms = ["page_10.png", "page_2.png", "page_1.png", "Page_3.png", "image.png"]
    assert sorted(noms, key=images.natural_key) == [
        "image.png",
        "page_1.png",
        "page_2.png",
        "Page_3.png",
        "page_10.png",
    ]


def test_sanitize_stem() -> None:
    assert images.sanitize_stem('Titre: "mon" <album>?') == "Titre_ _mon_ _album__"
    assert images.sanitize_stem("  ...  ") == "gallery"
    assert images.sanitize_stem("", fallback="album") == "album"
    assert len(images.sanitize_stem("x" * 300)) == 120


def test_find_images_filtre_et_trie(tmp_path: Path) -> None:
    (tmp_path / "pages").mkdir()
    (tmp_path / "pages" / "page_10.png").write_bytes(b"10")
    (tmp_path / "pages" / "page_2.jpg").write_bytes(b"2")
    (tmp_path / "pages" / "page_1.png").write_bytes(b"1")
    (tmp_path / "notes.txt").write_text("pas une image", encoding="utf-8")
    (tmp_path / "page_3.png.part").write_bytes(b"partiel")
    (tmp_path / ".cache.png").write_bytes(b"cache")
    trouvees = images.find_images(tmp_path)
    assert [p.relative_to(tmp_path).as_posix() for p in trouvees] == [
        "pages/page_1.png",
        "pages/page_2.jpg",
        "pages/page_10.png",
    ]


def test_create_cbz_ordre_des_pages(tmp_path: Path) -> None:
    galerie = tmp_path / "site_galerie" / "album"
    (galerie / "sous").mkdir(parents=True)
    (galerie / "page_10.png").write_bytes(b"page dix")
    (galerie / "page_2.png").write_bytes(b"page deux")
    (galerie / "page_1.png").write_bytes(b"page un")
    (galerie / "sous" / "page_3.jpg").write_bytes(b"page trois")
    (galerie / "notes.txt").write_text("à ignorer", encoding="utf-8")

    archive = images.create_cbz(tmp_path)

    # Le dossier commun des images est « album » : l'archive est placée juste à côté.
    assert archive == (tmp_path / "site_galerie" / "album.cbz").resolve()
    assert archive.is_file()
    with zipfile.ZipFile(archive) as zf:
        noms = zf.namelist()
        assert noms == ["001.png", "002.png", "003.png", "004.jpg"]
        assert zf.read("001.png") == b"page un"
        assert zf.read("002.png") == b"page deux"
        assert zf.read("003.png") == b"page dix"
        assert zf.read("004.jpg") == b"page trois"
    assert not list(tmp_path.rglob("*.tmp"))


def test_create_cbz_images_a_la_racine(tmp_path: Path) -> None:
    (tmp_path / "b.png").write_bytes(b"b")
    (tmp_path / "a.png").write_bytes(b"a")
    archive = images.create_cbz(tmp_path, default_name="Ma galerie !")
    assert archive == (tmp_path / "Ma galerie !.cbz").resolve()
    with zipfile.ZipFile(archive) as zf:
        assert zf.namelist() == ["001.png", "002.png"]
        assert zf.read("001.png") == b"a"


def test_create_cbz_dossiers_multiples(tmp_path: Path) -> None:
    (tmp_path / "d1").mkdir()
    (tmp_path / "d2").mkdir()
    (tmp_path / "d1" / "1.png").write_bytes(b"1")
    (tmp_path / "d2" / "10.png").write_bytes(b"10")
    (tmp_path / "d2" / "2.png").write_bytes(b"2")
    archive = images.create_cbz(tmp_path, default_name="melange")
    assert archive == (tmp_path / "melange.cbz").resolve()
    with zipfile.ZipFile(archive) as zf:
        assert zf.namelist() == ["001.png", "002.png", "003.png"]
        assert zf.read("001.png") == b"1"
        assert zf.read("002.png") == b"2"
        assert zf.read("003.png") == b"10"


def test_create_cbz_sans_image(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("rien", encoding="utf-8")
    with pytest.raises(DownloadError, match="Aucune image"):
        images.create_cbz(tmp_path)


def test_build_command(tmp_path: Path) -> None:
    job = make_job(kind="images", url="https://www.pixiv.net/artworks/123")
    commande = images.build_command(job, tmp_path, ["gallery-dl"])
    assert commande[:3] == ["gallery-dl", "--destination", str(tmp_path)]
    assert "--no-colors" in commande
    assert commande[commande.index("--retries") + 1] == "4"
    assert commande[-2:] == ["--", job.url]


def test_download_avec_cbz(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    progression: list[float] = []

    def faux_run(commande, *, cwd=None, should_stop=None, on_line=None, env=None):
        album = tmp_path / "site" / "album"
        album.mkdir(parents=True)
        (album / "page_2.jpg").write_bytes(b"deux")
        (album / "page_1.jpg").write_bytes(b"un")
        return ProcessResult(returncode=0, stopped=False, output_tail=())

    monkeypatch.setattr(images, "run_process", faux_run)
    job = make_job(kind="images", make_cbz=True, url="https://example.com/galerie")
    images.download(job, tmp_path, FakeTools(), lambda: False, progression.append)

    archive = tmp_path / "site" / "album.cbz"
    assert archive.is_file()
    with zipfile.ZipFile(archive) as zf:
        assert zf.read("001.jpg") == b"un"
        assert zf.read("002.jpg") == b"deux"
    assert progression[-1] == 100.0


def test_download_sans_cbz(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def faux_run(commande, *, cwd=None, should_stop=None, on_line=None, env=None):
        (tmp_path / "image.png").write_bytes(b"png")
        return ProcessResult(returncode=0, stopped=False, output_tail=())

    monkeypatch.setattr(images, "run_process", faux_run)
    progression: list[float] = []
    job = make_job(kind="images", make_cbz=False, url="https://example.com/galerie")
    images.download(job, tmp_path, FakeTools(), lambda: False, progression.append)
    assert (tmp_path / "image.png").is_file()
    assert not list(tmp_path.rglob("*.cbz"))
    assert progression == [100.0]


def test_download_galerie_sans_image_ne_plante_pas(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def faux_run(commande, *, cwd=None, should_stop=None, on_line=None, env=None):
        (tmp_path / "clip.mp4").write_bytes(b"video")
        return ProcessResult(returncode=0, stopped=False, output_tail=())

    monkeypatch.setattr(images, "run_process", faux_run)
    progression: list[float] = []
    job = make_job(kind="images", make_cbz=True)
    images.download(job, tmp_path, FakeTools(), lambda: False, progression.append)
    assert not list(tmp_path.rglob("*.cbz"))
    assert progression == [100.0]


def test_download_aucun_fichier(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        images,
        "run_process",
        lambda *a, **k: ProcessResult(returncode=0, stopped=False, output_tail=("No results",)),
    )
    with pytest.raises(DownloadError, match="aucun fichier"):
        images.download(make_job(kind="images"), tmp_path, FakeTools(), lambda: False, lambda _p: None)


def test_download_arret_demande(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        images,
        "run_process",
        lambda *a, **k: ProcessResult(returncode=1, stopped=True, output_tail=()),
    )
    with pytest.raises(DownloadStopped):
        images.download(make_job(kind="images"), tmp_path, FakeTools(), lambda: False, lambda _p: None)


def test_download_echec(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        images,
        "run_process",
        lambda *a, **k: ProcessResult(returncode=4, stopped=False, output_tail=("HTTP 403",)),
    )
    with pytest.raises(DownloadError, match="gallery-dl a échoué") as erreur:
        images.download(make_job(kind="images"), tmp_path, FakeTools(), lambda: False, lambda _p: None)
    assert "HTTP 403" in str(erreur.value)
