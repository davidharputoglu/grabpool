"""Configuration de Grabpool : dossier de données, destination et parallélisme."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from .errors import QueueError

MAX_PARALLEL_DEFAULT = 2
CONFIG_FILENAME = "config.json"
DEFAULT_LANGUAGE = "fr"
# Langues de l'interface : six langues principales et langues turciques.
LANGUAGES = (
    "fr",
    "en",
    "es",
    "it",
    "pt",
    "ar",
    "tr",
    "az",
    "tk",
    "uz",
    "kk",
    "ky",
    "tt",
    "ba",
    "cv",
    "sah",
    "ug",
    "kaa",
    "gag",
    "crh",
)


def default_data_dir() -> Path:
    """Retourne le dossier de données : variable d'environnement ou ~/.grabpool."""
    valeur = os.environ.get("GRABPOOL_DATA_DIR")
    if valeur:
        return Path(valeur).expanduser().resolve()
    return (Path.home() / ".grabpool").resolve()


@dataclass(frozen=True)
class Config:
    """Réglages persistants de Grabpool."""

    download_dir: Path
    max_parallel: int = MAX_PARALLEL_DEFAULT
    language: str = DEFAULT_LANGUAGE

    def to_dict(self) -> dict[str, object]:
        return {
            "download_dir": str(self.download_dir),
            "max_parallel": self.max_parallel,
            "language": self.language,
        }


def _default_config(data_dir: Path) -> Config:
    return Config(download_dir=(data_dir / "downloads").resolve())


def validate_max_parallel(value: int) -> int:
    """Vérifie que la limite de parallélisme est un entier positif."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise QueueError("Le nombre de téléchargements en parallèle doit être un entier supérieur ou égal à 1.")
    return value


def validate_language(value: object) -> str:
    """Vérifie que la langue fait partie des langues prises en charge."""
    if not isinstance(value, str) or value not in LANGUAGES:
        raise QueueError(f"Langue inconnue : {value} (choix : {', '.join(LANGUAGES)}).")
    return value


def _resolve_download_dir(value: object, data_dir: Path, fallback: Path) -> Path:
    if not isinstance(value, str) or not value.strip():
        return fallback
    chemin = Path(value).expanduser()
    if not chemin.is_absolute():
        chemin = data_dir / chemin
    return chemin.resolve()


def load_config(data_dir: Path) -> Config:
    """Lit config.json. Un fichier absent ou abîmé retombe sur les valeurs par défaut."""
    data_dir = Path(data_dir).expanduser().resolve()
    defaults = _default_config(data_dir)
    chemin = data_dir / CONFIG_FILENAME
    if not chemin.exists():
        return defaults

    try:
        brut = json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaults
    if not isinstance(brut, dict):
        return defaults

    download_dir = _resolve_download_dir(brut.get("download_dir"), data_dir, defaults.download_dir)
    max_parallel = brut.get("max_parallel", MAX_PARALLEL_DEFAULT)
    try:
        max_parallel = validate_max_parallel(max_parallel)
    except QueueError:
        max_parallel = MAX_PARALLEL_DEFAULT
    language = brut.get("language", DEFAULT_LANGUAGE)
    try:
        language = validate_language(language)
    except QueueError:
        language = DEFAULT_LANGUAGE
    return Config(download_dir=download_dir, max_parallel=max_parallel, language=language)


def save_config(data_dir: Path, config: Config) -> None:
    """Écrit config.json de façon lisible et validée."""
    data_dir = Path(data_dir).expanduser().resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    max_parallel = validate_max_parallel(config.max_parallel)
    language = validate_language(config.language)
    download_dir = Path(config.download_dir).expanduser().resolve()
    propre = Config(download_dir=download_dir, max_parallel=max_parallel, language=language)
    chemin = data_dir / CONFIG_FILENAME
    chemin.write_text(json.dumps(propre.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def ensure_config_file(data_dir: Path) -> Config:
    """Charge la configuration et crée config.json au premier lancement."""
    data_dir = Path(data_dir).expanduser().resolve()
    config = load_config(data_dir)
    if not (data_dir / CONFIG_FILENAME).exists():
        save_config(data_dir, config)
    return config
