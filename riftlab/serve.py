"""Daily use: `python -m riftlab.serve` builds the UI if needed, serves the API and the UI, then opens the browser."""

from __future__ import annotations

import argparse
import sys
import threading
import webbrowser

import uvicorn

from riftlab.webbuild import WEB_DIST, ensure_front

HOST = "127.0.0.1"  # never exposed on the network


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m riftlab.serve", description="Lance RiftLab en local.")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true", help="ne pas ouvrir le navigateur")
    parser.add_argument(
        "--no-build", action="store_true", help="ne pas vérifier ni reconstruire l'interface (web/dist)"
    )
    args = parser.parse_args(argv)

    # Build before importing riftlab.api.main: it only serves web/dist if it exists at import time.
    if args.no_build:
        if not (WEB_DIST / "index.html").exists():
            print("Interface non compilée : relance sans --no-build, ou `npm run build` dans web/.", file=sys.stderr)
            return 1
    elif not ensure_front():
        return 1

    url = f"http://{HOST}:{args.port}/"
    print(f"RiftLab : {url}  (Ctrl+C pour arrêter)")
    if not args.no_browser:
        threading.Timer(1.0, webbrowser.open, args=(url,)).start()
    uvicorn.run("riftlab.api.main:app", host=HOST, port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
