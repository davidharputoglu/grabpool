"""Interface en ligne de commande de Grabpool (phase 1)."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from . import __version__
from .config import LANGUAGES, default_data_dir
from .db import Job
from .detect import VALID_AUDIO_FORMATS, VALID_KINDS, VALID_QUALITIES, resolve_kind
from .errors import GrabpoolError
from .queue import DownloadQueue

KIND_LABELS = {"video": "vidéo", "music": "musique", "images": "images", "file": "fichier"}
STATUS_LABELS = {
    "queued": "en attente",
    "downloading": "en cours",
    "paused": "en pause",
    "completed": "terminé",
    "error": "erreur",
    "cancelled": "annulé",
}
ACTION_LABELS = {
    "paused": "En pause",
    "pause_requested": "Mise en pause demandée",
    "queued": "Remis en attente",
    "pause_cancelled": "Pause annulée, téléchargement maintenu",
    "cancelled": "Annulé",
    "cancel_requested": "Annulation demandée",
    "removed": "Retiré (fichiers téléchargés conservés)",
    "busy": "Non retiré : téléchargement en cours (annulez-le d'abord)",
}


def _truncate(text: str, limit: int) -> str:
    propre = " ".join((text or "").split())
    return propre if len(propre) <= limit else propre[: limit - 1] + "…"


def _display_status(job: Job) -> str:
    if job.status == "downloading":
        if job.cancel_requested:
            return "annulation demandée"
        if job.pause_requested:
            return "pause demandée"
    return STATUS_LABELS.get(job.status, job.status)


def _print_table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> None:
    largeurs = [len(str(entete)) for entete in headers]
    for ligne in rows:
        for index, cellule in enumerate(ligne):
            largeurs[index] = max(largeurs[index], len(str(cellule)))
    for index, entete in enumerate(headers):
        if index == len(headers) - 1:
            print(entete)
        else:
            print(str(entete).ljust(largeurs[index]), end="  ")
    separateur = ["-" * largeur for largeur in largeurs]
    print("  ".join(separateur))
    for ligne in rows:
        morceaux = [str(cellule).ljust(largeurs[index]) for index, cellule in enumerate(ligne)]
        print("  ".join(morceaux).rstrip())


def _ask_group(url: str) -> bool:
    """Demande à l'utilisateur s'il veut tout le groupe. Non par défaut."""
    if not sys.stdin.isatty():
        return False
    try:
        reponse = input(
            "Télécharger tout le groupe (playlist, chaîne) pour ce lien ?\n"
            f"  {url}\n[o/N] "
        )
    except EOFError:
        return False
    return reponse.strip().lower() in ("o", "oui", "y", "yes")


def cmd_add(service: DownloadQueue, args: argparse.Namespace) -> int:
    ajoutes = 0
    echecs = 0
    for url in args.urls:
        try:
            type_final = resolve_kind(url, args.kind)
            groupe = args.group
            if type_final in ("video", "music") and groupe is None:
                groupe = _ask_group(url)
            job = service.add(
                url,
                kind=type_final,
                quality=args.quality,
                group=groupe,
                audio_format=args.audio_format,
                make_cbz=args.cbz,
                dest_dir=args.dest_dir,
            )
        except GrabpoolError as exc:
            print(f"Erreur pour « {url} » : {exc}", file=sys.stderr)
            echecs += 1
            continue

        details: list[str] = []
        if job.kind in ("video", "music"):
            details.append("groupe : oui" if job.group_requested else "groupe : non")
        if job.kind == "images":
            details.append("cbz : oui" if job.make_cbz else "cbz : non")
        suffixe = f" ({', '.join(details)})" if details else ""
        print(f"Ajouté #{job.id} [{job.kind}] {job.url}{suffixe}")
        ajoutes += 1

    if ajoutes and echecs:
        print(f"{ajoutes} lien(s) ajouté(s), {echecs} en erreur.", file=sys.stderr)
    return 1 if echecs else 0


def cmd_run(service: DownloadQueue, args: argparse.Namespace) -> int:
    try:
        resume = service.run(max_parallel=args.max_parallel, on_event=print)
    except KeyboardInterrupt:
        print("\nArrêt demandé.", file=sys.stderr)
        return 130
    print(
        "File terminée : "
        f"{resume.completed} terminé(s), {resume.errors} erreur(s), "
        f"{resume.paused} en pause, {resume.cancelled} annulé(s)."
    )
    return 1 if resume.errors else 0


def cmd_status(service: DownloadQueue, _args: argparse.Namespace) -> int:
    jobs = service.status_jobs()
    if not jobs:
        print("Aucun téléchargement en attente ou en cours.")
        print("Utilisez « add » pour ajouter un lien, « history » pour voir les travaux finis.")
        return 0
    lignes = [
        [
            f"#{job.id}",
            KIND_LABELS.get(job.kind, job.kind),
            _display_status(job),
            f"{job.progress:.1f}%",
            _truncate(job.url, 70),
        ]
        for job in jobs
    ]
    _print_table(["ID", "TYPE", "ÉTAT", "PROGRESSION", "LIEN"], lignes)
    return 0


def cmd_history(service: DownloadQueue, args: argparse.Namespace) -> int:
    jobs = service.history(limit=args.limit)
    if not jobs:
        print("Aucun historique.")
        return 0
    lignes = []
    for job in jobs:
        fini = (job.finished_at or "").replace("T", " ")[:19]
        details = _truncate(job.error or "", 60)
        lignes.append(
            [
                f"#{job.id}",
                KIND_LABELS.get(job.kind, job.kind),
                STATUS_LABELS.get(job.status, job.status),
                f"{job.progress:.0f}%",
                fini,
                _truncate(job.url, 55),
                details,
            ]
        )
    _print_table(["ID", "TYPE", "ÉTAT", "PROGR.", "FIN (UTC)", "LIEN", "DÉTAIL"], lignes)
    return 0


def _cmd_action(service: DownloadQueue, args: argparse.Namespace, nom: str) -> int:
    methode = getattr(service, nom)
    resultats = methode(args.target)
    if not resultats:
        print("Aucun changement.")
        return 0
    for action, job in resultats:
        libelle = ACTION_LABELS.get(action, action)
        print(f"{libelle} : #{job.id} {job.url}")
    return 0


def cmd_pause(service: DownloadQueue, args: argparse.Namespace) -> int:
    return _cmd_action(service, args, "pause")


def cmd_resume(service: DownloadQueue, args: argparse.Namespace) -> int:
    return _cmd_action(service, args, "resume")


def cmd_cancel(service: DownloadQueue, args: argparse.Namespace) -> int:
    return _cmd_action(service, args, "cancel")


def cmd_retry(service: DownloadQueue, args: argparse.Namespace) -> int:
    return _cmd_action(service, args, "retry")


def cmd_remove(service: DownloadQueue, args: argparse.Namespace) -> int:
    return _cmd_action(service, args, "remove")


def cmd_config(service: DownloadQueue, args: argparse.Namespace) -> int:
    if args.download_dir is not None or args.max_parallel is not None or args.language is not None:
        config = service.update_config(
            download_dir=args.download_dir,
            max_parallel=args.max_parallel,
            language=args.language,
        )
        print("Configuration enregistrée.")
    else:
        config = service.config
    print(f"Dossier de données : {service.data_dir}")
    print(f"Dossier de téléchargement : {config.download_dir}")
    print(f"Téléchargements en parallèle : {config.max_parallel}")
    print(f"Langue de l'interface : {config.language}")
    return 0


def cmd_web(service: DownloadQueue, args: argparse.Namespace) -> int:
    from .web import serve

    return serve(service, host=args.host, port=args.port, open_browser=args.open_browser)


def _add_data_dir_option(parser: argparse.ArgumentParser, *, root: bool) -> None:
    parser.add_argument(
        "--data-dir",
        default=None if root else argparse.SUPPRESS,
        metavar="DOSSIER",
        help="Dossier des données Grabpool (défaut : ~/.grabpool ou GRABPOOL_DATA_DIR).",
    )


def build_parser() -> argparse.ArgumentParser:
    """Construit l'analyseur de commandes."""
    parser = argparse.ArgumentParser(
        prog="grabpool",
        description="Grabpool 0.1 — moteur de téléchargement en ligne de commande.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    _add_data_dir_option(parser, root=True)
    sous = parser.add_subparsers(dest="command", required=True)
    commun = argparse.ArgumentParser(add_help=False)
    _add_data_dir_option(commun, root=False)

    p_add = sous.add_parser(
        "add",
        parents=[commun],
        help="Ajouter un ou plusieurs liens à la file",
        description=(
            "Ajoute des liens à la file. Sans --type, le type est détecté automatiquement. "
            "Pour une vidéo ou une musique, --group demande tout le groupe ; sans choix en "
            "terminal interactif, le groupe n'est pas téléchargé."
        ),
    )
    p_add.add_argument("urls", nargs="+", metavar="URL", help="Lien(s) HTTP ou HTTPS.")
    p_add.add_argument(
        "--type",
        dest="kind",
        choices=("auto", *VALID_KINDS),
        default="auto",
        help="Type du lien (défaut : auto). « music » extrait l'audio.",
    )
    p_add.add_argument(
        "--quality",
        choices=VALID_QUALITIES,
        default="best",
        help="Qualité vidéo : best, 1080p, 720p ou audio seul (défaut : best).",
    )
    p_add.add_argument(
        "--audio-format",
        choices=VALID_AUDIO_FORMATS,
        default="mp3",
        help="Format audio pour music ou quality=audio : mp3, m4a ou opus (défaut : mp3).",
    )
    groupe = p_add.add_mutually_exclusive_group()
    groupe.add_argument("--group", dest="group", action="store_true", help="Télécharger tout le groupe (playlist, chaîne).")
    groupe.add_argument("--no-group", dest="group", action="store_false", help="Télécharger un seul élément du groupe.")
    p_add.set_defaults(group=None)
    cbz = p_add.add_mutually_exclusive_group()
    cbz.add_argument("--cbz", dest="cbz", action="store_true", help="Créer une archive .cbz pour une galerie d'images.")
    cbz.add_argument("--no-cbz", dest="cbz", action="store_false", help="Ne pas créer d'archive .cbz.")
    p_add.set_defaults(cbz=None)
    p_add.add_argument("-d", "--dir", dest="dest_dir", default=None, metavar="DOSSIER", help="Dossier de destination pour ces liens.")
    p_add.set_defaults(handler=cmd_add)

    p_run = sous.add_parser(
        "run",
        parents=[commun],
        help="Traiter la file d'attente",
        description=(
            "Traite la file d'attente et s'arrête quand il n'y a plus de travail. "
            "Ctrl+C met les téléchargements en cours en pause ; « run » reprend ensuite."
        ),
    )
    p_run.add_argument("--max-parallel", type=int, default=None, metavar="N", help="Limite de téléchargements en parallèle pour cette exécution.")
    p_run.set_defaults(handler=cmd_run)

    p_status = sous.add_parser("status", parents=[commun], help="Afficher la file en attente et en cours")
    p_status.set_defaults(handler=cmd_status)

    p_history = sous.add_parser("history", parents=[commun], help="Afficher l'historique (terminés, erreurs, annulés)")
    p_history.add_argument("--limit", type=int, default=None, metavar="N", help="Nombre maximal de lignes.")
    p_history.set_defaults(handler=cmd_history)

    for nom, aide, fonction in (
        ("pause", "Mettre en pause (ID ou all)", cmd_pause),
        ("resume", "Reprendre (ID ou all)", cmd_resume),
        ("cancel", "Annuler et supprimer les fichiers partiels (ID ou all)", cmd_cancel),
        ("retry", "Réessayer un travail en erreur ou annulé (ID ou all)", cmd_retry),
        ("remove", "Retirer de la liste sans effacer les fichiers finis (ID ou all)", cmd_remove),
    ):
        p_action = sous.add_parser(nom, parents=[commun], help=aide)
        p_action.add_argument("target", metavar="ID|all", help="Numéro du travail, ou « all ».")
        p_action.set_defaults(handler=fonction)

    p_config = sous.add_parser("config", parents=[commun], help="Afficher ou modifier la configuration")
    p_config.add_argument("--download-dir", default=None, metavar="DOSSIER", help="Nouveau dossier de téléchargement par défaut.")
    p_config.add_argument("--max-parallel", type=int, default=None, metavar="N", help="Nouvelle limite de téléchargements en parallèle.")
    p_config.add_argument(
        "--language",
        default=None,
        choices=LANGUAGES,
        metavar="CODE",
        help=f"Langue de l'interface ({', '.join(LANGUAGES)}).",
    )
    p_config.set_defaults(handler=cmd_config)

    p_web = sous.add_parser(
        "web",
        parents=[commun],
        help="Lancer l'interface web locale",
        description=(
            "Lance l'interface web locale et le moteur. Le serveur écoute uniquement sur "
            "127.0.0.1 par défaut. Ctrl+C arrête l'interface ; les téléchargements en cours "
            "reprendront au prochain démarrage."
        ),
    )
    p_web.add_argument("--port", type=int, default=8765, metavar="PORT", help="Port d'écoute (défaut : 8765).")
    p_web.add_argument("--host", default="127.0.0.1", metavar="HÔTE", help="Adresse d'écoute (défaut : 127.0.0.1).")
    p_web.add_argument(
        "--no-open",
        dest="open_browser",
        action="store_false",
        help="Ne pas ouvrir automatiquement le navigateur.",
    )
    p_web.set_defaults(handler=cmd_web)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Point d'entrée de la commande « grabpool »."""
    parser = build_parser()
    args = parser.parse_args(argv)
    data_dir = Path(args.data_dir).expanduser().resolve() if args.data_dir else default_data_dir()
    try:
        service = DownloadQueue(data_dir)
        return int(args.handler(service, args) or 0)
    except GrabpoolError as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrompu.", file=sys.stderr)
        return 130
    except OSError as exc:
        print(f"Erreur d'accès au fichier : {exc}", file=sys.stderr)
        return 1
