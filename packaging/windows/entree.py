"""Point d'entrée de l'exécutable Windows portable de Grabpool."""

from __future__ import annotations

import sys

from app.main import main

if __name__ == "__main__":
    if len(sys.argv) == 1:
        # Double-clic sur l'exécutable : ouvrir l'interface web.
        sys.argv.append("web")
    raise SystemExit(main())
