"""Fabriques de données pour les tests unitaires."""

from __future__ import annotations

from pathlib import Path

from app.db import Job


def make_job(**changes: object) -> Job:
    """Construit un Job complet avec des valeurs par défaut pratiques."""
    valeurs: dict[str, object] = {
        "id": 1,
        "url": "https://example.com/video",
        "kind": "video",
        "quality": "best",
        "group_requested": False,
        "audio_format": "mp3",
        "make_cbz": False,
        "dest_dir": Path("/tmp/grabpool-dest"),
        "work_dir": Path("/tmp/grabpool-work"),
        "status": "downloading",
        "progress": 0.0,
        "title": None,
        "error": None,
        "attempts": 1,
        "pause_requested": False,
        "cancel_requested": False,
        "created_at": "2026-01-01T00:00:00+00:00",
        "started_at": "2026-01-01T00:00:01+00:00",
        "finished_at": None,
        "outputs": (),
    }
    valeurs.update(changes)
    return Job(**valeurs)  # type: ignore[arg-type]


class FakeTools:
    """Résolveur factice : retourne des commandes fixes par nom d'outil."""

    def __init__(self, tools: dict[str, list[str]] | None = None):
        self.tools = {
            "yt-dlp": ["yt-dlp"],
            "ffmpeg": ["ffmpeg"],
            "gallery-dl": ["gallery-dl"],
            "aria2c": ["aria2c"],
        }
        if tools:
            self.tools.update(tools)

    def resolve(self, name: str) -> list[str]:
        return list(self.tools[name])
