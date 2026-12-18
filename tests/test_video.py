"""Tests du téléchargeur vidéo et audio (yt-dlp)."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.downloaders import video
from app.downloaders.common import ProcessResult
from app.errors import DownloadError, DownloadStopped
from tests.factories import FakeTools, make_job


@pytest.mark.parametrize(
    ("qualite", "attendu"),
    [("best", "bv*+ba/b"), ("1080p", "bv*[height<=1080]+ba/b[height<=1080]/bv*+ba/b"), ("720p", "bv*[height<=720]+ba/b[height<=720]/bv*+ba/b")],
)
def test_build_command_qualites_video(tmp_path: Path, qualite: str, attendu: str) -> None:
    job = make_job(quality=qualite)
    commande = video.build_command(job, tmp_path, ["yt-dlp"], ["ffmpeg"])
    assert "--format" in commande
    assert commande[commande.index("--format") + 1] == attendu
    assert "--merge-output-format" in commande
    assert commande[commande.index("--merge-output-format") + 1] == "mp4"
    assert "--extract-audio" not in commande
    assert commande[-2:] == ["--", job.url]
    assert commande[commande.index("--paths") + 1] == str(tmp_path)
    assert commande[commande.index("--output") + 1] == video.OUTPUT_TEMPLATE
    assert commande[commande.index("--ffmpeg-location") + 1] == "ffmpeg"


def test_build_command_audio_seul(tmp_path: Path) -> None:
    job = make_job(kind="video", quality="audio", audio_format="opus")
    commande = video.build_command(job, tmp_path, ["yt-dlp"], ["ffmpeg"])
    assert "--extract-audio" in commande
    assert commande[commande.index("--audio-format") + 1] == "opus"
    assert "--format" not in commande
    assert "--merge-output-format" not in commande


def test_build_command_musique_force_l_extraction(tmp_path: Path) -> None:
    job = make_job(kind="music", quality="best", audio_format="m4a")
    commande = video.build_command(job, tmp_path, ["yt-dlp"], ["ffmpeg"])
    assert "--extract-audio" in commande
    assert commande[commande.index("--audio-format") + 1] == "m4a"


def test_build_command_groupe_oui(tmp_path: Path) -> None:
    job = make_job(url="https://www.youtube.com/playlist?list=PL123", group_requested=True)
    commande = video.build_command(job, tmp_path, ["yt-dlp"], ["ffmpeg"])
    assert "--yes-playlist" in commande
    assert "--no-playlist" not in commande
    assert "--playlist-items" not in commande


def test_build_command_groupe_non_sur_playlist_unique(tmp_path: Path) -> None:
    job = make_job(url="https://www.youtube.com/playlist?list=PL123", group_requested=False)
    commande = video.build_command(job, tmp_path, ["yt-dlp"], ["ffmpeg"])
    assert "--no-playlist" in commande
    assert commande[commande.index("--playlist-items") + 1] == "1"


def test_build_command_video_seule_dans_une_playlist(tmp_path: Path) -> None:
    job = make_job(url="https://www.youtube.com/watch?v=abc&list=PL123", group_requested=False)
    commande = video.build_command(job, tmp_path, ["yt-dlp"], ["ffmpeg"])
    assert "--no-playlist" in commande
    assert "--playlist-items" not in commande


@pytest.mark.parametrize(
    ("url", "groupe"),
    [
        ("https://www.youtube.com/watch?v=abc&list=PL123", False),
        ("https://www.youtube.com/playlist?list=PL123", True),
        ("https://www.youtube.com/@chaine/videos", True),
        ("https://www.youtube.com/channel/UC123", True),
        ("https://www.youtube.com/c/Chaine", True),
        ("https://www.youtube.com/user/Ancien", True),
        ("https://youtu.be/abc?list=PL123", False),
        ("https://vimeo.com/album/123", False),
    ],
)
def test_is_group_url(url: str, groupe: bool) -> None:
    assert video.is_group_url(url) is groupe


def test_progression_video_simple() -> None:
    etat = video._ProgressState()
    assert etat.update("[download]   0.0% of 10.00MiB") == 0.0
    assert etat.update("[download]  42.5% of 10.00MiB at 1.00MiB/s") == 42.5
    assert etat.update("[download] 100.0% of 10.00MiB") == 99.9
    assert etat.update("ligne sans progression") is None


def test_progression_playlist_globale() -> None:
    etat = video._ProgressState()
    assert etat.update("[download] Downloading item 2 of 4") is None
    assert etat.update("[download]  50.0% of 1.00MiB") == 37.5
    assert etat.update("[download] Downloading item 4 of 4") is None
    assert etat.update("[download] 100.0% of 1.00MiB") == 99.9


def test_download_succes_et_progression(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    captures: dict[str, object] = {}

    def faux_run(commande, *, cwd=None, should_stop=None, on_line=None, env=None):
        captures["commande"] = list(commande)
        captures["cwd"] = cwd
        assert on_line is not None
        on_line("[download]  50.0% of 1.00MiB")
        return ProcessResult(returncode=0, stopped=False, output_tail=("fini",))

    monkeypatch.setattr(video, "run_process", faux_run)
    travail = tmp_path / "work"
    job = make_job(url="https://example.com/video")
    progres: list[float] = []
    video.download(job, travail, FakeTools(), lambda: False, progres.append)

    assert captures["commande"] == video.build_command(job, travail, ["yt-dlp"], ["ffmpeg"])
    assert captures["cwd"] == travail
    assert progres == [50.0]


def test_download_arret_demande(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        video,
        "run_process",
        lambda *a, **k: ProcessResult(returncode=1, stopped=True, output_tail=()),
    )
    with pytest.raises(DownloadStopped):
        video.download(make_job(), tmp_path, FakeTools(), lambda: False, lambda _p: None)


def test_download_echec(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        video,
        "run_process",
        lambda *a, **k: ProcessResult(returncode=2, stopped=False, output_tail=("ERROR: video indisponible",)),
    )
    with pytest.raises(DownloadError, match="yt-dlp a échoué") as erreur:
        video.download(make_job(), tmp_path, FakeTools(), lambda: False, lambda _p: None)
    assert "video indisponible" in str(erreur.value)
