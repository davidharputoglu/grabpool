"""Point d'entrée de Grabpool.

Le mode interne « --tool » sert aux exécutables autonomes (PyInstaller) :
il lance yt-dlp ou gallery-dl embarqués dans le même binaire.
"""

from __future__ import annotations

import sys

from .cli import main as cli_main

__all__ = ["main"]


def _run_tool(argv: list[str]) -> int:
    """Lance un outil Python embarqué (yt_dlp ou gallery_dl) avec ses arguments."""
    if not argv:
        return 2
    nom, reste = argv[0], argv[1:]
    try:
        if nom == "yt_dlp":
            import yt_dlp

            sys.argv = ["yt-dlp", *reste]
            code = yt_dlp.main()
        elif nom == "gallery_dl":
            import gallery_dl

            sys.argv = ["gallery-dl", *reste]
            code = gallery_dl.main()
        else:
            print(f"Outil embarqué inconnu : {nom}", file=sys.stderr)
            return 2
    except SystemExit as exc:
        code = exc.code
    return int(code or 0)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["--tool"]:
        return _run_tool(args[1:])
    return cli_main(args)


if __name__ == "__main__":
    raise SystemExit(main())
