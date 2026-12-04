"""Take the README screenshots from a running RiftLab (python -m riftlab.serve).

Drives headless Edge (or Chrome) through the DevTools protocol, replaces every
Riot ID shown on the page with a placeholder, and writes PNGs to docs/screenshots/.

    python tools/readme_screens.py [--base http://127.0.0.1:8000] [--match EUW1_...]
"""

import argparse
import asyncio
import base64
import itertools
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import httpx
import websockets

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "screenshots"
BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "msedge",
    "google-chrome",
    "chromium",
]
PORT = 9333
WIDTH, HEIGHT = 1440, 900

# Replace "Name#TAG" in every text node, so no Riot ID ends up in the repository.
MASK_JS = r"""
(() => {
  const re = /[^\s#·,()]+(?: [^\s#·,()]+)*#[A-Za-z0-9]{2,5}\b/g;
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n = 0;
  while (walker.nextNode()) {
    const node = walker.currentNode;
    if (re.test(node.nodeValue)) { node.nodeValue = node.nodeValue.replace(re, 'Joueur#EUW'); n++; }
    re.lastIndex = 0;
  }
  return n;
})()
"""


def find_browser() -> str:
    for candidate in BROWSERS:
        path = shutil.which(candidate) or (candidate if Path(candidate).exists() else None)
        if path:
            return path
    raise SystemExit("Edge ou Chrome introuvable.")


class Page:
    def __init__(self, ws):
        self.ws = ws
        self.ids = itertools.count(1)

    async def call(self, method: str, **params):
        msg_id = next(self.ids)
        await self.ws.send(json.dumps({"id": msg_id, "method": method, "params": params}))
        while True:
            msg = json.loads(await self.ws.recv())
            if msg.get("id") == msg_id:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})

    async def shoot(self, url: str, name: str, max_height: int) -> None:
        await self.call("Page.navigate", url=url)
        await asyncio.sleep(4)  # data requests + chart animations
        masked = await self.call("Runtime.evaluate", expression=MASK_JS, returnByValue=True)
        height = await self.call(
            "Runtime.evaluate", expression="document.documentElement.scrollHeight", returnByValue=True
        )
        h = min(int(height["result"]["value"]), max_height)
        shot = await self.call(
            "Page.captureScreenshot",
            format="png",
            captureBeyondViewport=True,
            clip={"x": 0, "y": 0, "width": WIDTH, "height": h, "scale": 1},
        )
        path = OUT / f"{name}.png"
        path.write_bytes(base64.b64decode(shot["data"]))
        print(f"{path.relative_to(ROOT)} ({WIDTH}x{h}, {masked['result']['value']} Riot ID masqué(s))")


async def run(base: str, match_id: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    profile = tempfile.mkdtemp(prefix="riftlab-shots-")
    proc = subprocess.Popen(
        [
            find_browser(),
            "--headless=new",
            f"--remote-debugging-port={PORT}",
            f"--user-data-dir={profile}",
            f"--window-size={WIDTH},{HEIGHT}",
            "--hide-scrollbars",
            "about:blank",
        ]
    )
    try:
        for _ in range(50):
            try:
                targets = httpx.get(f"http://127.0.0.1:{PORT}/json/list").json()
                pages = [t for t in targets if t["type"] == "page"]
                if pages:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.2)
        else:
            raise SystemExit("Le navigateur ne répond pas.")
        async with websockets.connect(pages[0]["webSocketDebuggerUrl"], max_size=None) as ws:
            page = Page(ws)
            await page.call("Page.enable")
            await page.call(
                "Emulation.setDeviceMetricsOverride",
                width=WIDTH, height=HEIGHT, deviceScaleFactor=1, mobile=False,
            )
            await page.shoot(f"{base}/", "tableau-de-bord", 1545)
            await page.shoot(f"{base}/analyses", "analyses-ml", 1690)
            await page.shoot(f"{base}/parties/{match_id}", "detail-partie", 1345)
    finally:
        proc.terminate()
        proc.wait()
        shutil.rmtree(profile, ignore_errors=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--match", help="partie du détail (par défaut la dernière)")
    args = parser.parse_args()
    match_id = args.match or httpx.get(f"{args.base}/api/matches").json()["matches"][0]["match_id"]
    asyncio.run(run(args.base, match_id))


if __name__ == "__main__":
    main()
