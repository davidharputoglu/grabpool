"""Exceptions communes du moteur Grabpool."""

from __future__ import annotations


class GrabpoolError(Exception):
    """Erreur connue de Grabpool, affichable sans trace technique."""


class LinkError(GrabpoolError):
    """Lien ou option invalide."""


class UnsupportedLink(LinkError):
    """Lien non pris en charge dans cette version (par exemple un torrent)."""


class DownloadError(GrabpoolError):
    """Échec d'un téléchargement."""


class ToolNotFound(DownloadError):
    """Outil externe introuvable."""


class DownloadStopped(Exception):
    """Téléchargement interrompu par une pause, une annulation ou un arrêt."""


class QueueError(GrabpoolError):
    """Erreur de la file d'attente ou de la configuration."""
