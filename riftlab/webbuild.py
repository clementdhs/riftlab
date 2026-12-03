"""Build the Vue front-end (web/dist) when it is missing or older than its sources.

Used by `python -m riftlab.serve`, so that after a `git pull` one command is enough.
This module must stay light: `riftlab.api.main` decides at import time whether to serve
web/dist, so the front has to be built before the app is imported.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from riftlab.config import PROJECT_ROOT

WEB_DIR = PROJECT_ROOT / "web"
WEB_DIST = WEB_DIR / "dist"

# Files outside web/src whose change calls for a new build.
ROOT_SOURCES = ("index.html", "package.json", "package-lock.json", "vite.config.ts", "tsconfig.json")

Runner = Callable[..., subprocess.CompletedProcess]


def _warn(message: str) -> None:
    print(message, file=sys.stderr)


def _source_files(web: Path) -> list[Path]:
    files = [web / name for name in ROOT_SOURCES if (web / name).is_file()]
    src = web / "src"
    if src.is_dir():
        files += [p for p in src.rglob("*") if p.is_file() and not p.name.endswith((".test.ts", ".spec.ts"))]
    return files


def needs_build(web: Path = WEB_DIR) -> bool:
    """True if web/dist/index.html is missing or older than one of the front sources."""
    built = web / "dist" / "index.html"
    if not built.is_file():
        return True
    built_at = built.stat().st_mtime
    return any(p.stat().st_mtime > built_at for p in _source_files(web))


def needs_install(web: Path = WEB_DIR) -> bool:
    """True if node_modules is missing or older than package-lock.json (new dependencies pulled)."""
    installed = web / "node_modules" / ".package-lock.json"  # written by npm at each install
    if not installed.is_file():
        return True
    lock = web / "package-lock.json"
    return lock.is_file() and lock.stat().st_mtime > installed.stat().st_mtime


def find_npm() -> str | None:
    """Full path of npm (npm.cmd on Windows), so it runs without shell=True."""
    return shutil.which("npm.cmd" if os.name == "nt" else "npm")


def ensure_front(web: Path = WEB_DIR, run: Runner = subprocess.run) -> bool:
    """Build the front if needed. Returns False only when there is no usable web/dist."""
    if not needs_build(web):
        return True
    has_old = (web / "dist" / "index.html").is_file()
    old_note = (
        "RiftLab démarre avec l'ancienne interface (elle peut ne pas correspondre à l'API)."
        if has_old
        else "Aucune interface compilée : RiftLab ne peut pas démarrer."
    )

    npm = find_npm()
    if npm is None:
        _warn(
            "Interface à reconstruire, mais npm est introuvable : installe Node.js 22 "
            "(https://nodejs.org/) puis relance.\n" + old_note
        )
        return has_old

    steps = []
    if needs_install(web):
        steps.append(("Installation des dépendances de l'interface (npm ci)…", [npm, "ci"]))
    steps.append(("Compilation de l'interface (npm run build)…", [npm, "run", "build"]))
    for label, command in steps:
        print(label, flush=True)
        try:
            result = run(command, cwd=web)
        except OSError as exc:
            _warn(f"Impossible de lancer npm : {exc}\n" + old_note)
            return (web / "dist" / "index.html").is_file()
        if result.returncode != 0:
            _warn(f"Échec de « {' '.join(command[1:])} » (code {result.returncode}) : voir l'erreur au-dessus.\n" + old_note)
            # vite empties dist before writing: re-check that something is left to serve
            return (web / "dist" / "index.html").is_file()
    print("Interface à jour.", flush=True)
    return True
