"""Daily use: `python -m riftlab.serve` serves the API and the built UI, then opens the browser."""

from __future__ import annotations

import argparse
import sys
import threading
import webbrowser

import uvicorn

from riftlab.api.main import WEB_DIST

HOST = "127.0.0.1"  # never exposed on the network


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m riftlab.serve", description="Lance RiftLab en local.")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true", help="ne pas ouvrir le navigateur")
    args = parser.parse_args(argv)

    if not (WEB_DIST / "index.html").exists():
        print("Interface non compilée : lance d'abord `npm run build` dans le dossier web/.", file=sys.stderr)
        return 1

    url = f"http://{HOST}:{args.port}/"
    print(f"RiftLab : {url}  (Ctrl+C pour arrêter)")
    if not args.no_browser:
        threading.Timer(1.0, webbrowser.open, args=(url,)).start()
    uvicorn.run("riftlab.api.main:app", host=HOST, port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
