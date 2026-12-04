"""Regenerate riftlab/item_catalog.json from Riot's Data Dragon (static files, not the Riot API).

    python tools/item_catalog.py [--version 16.23.1]

Keeps only the Summoner's Rift items, with their French name, total cost, components and kind
(see riftlab.purchases.item_kind). Run it again after a big item patch, then rebuild the base.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import httpx

OUT = Path(__file__).resolve().parents[1] / "riftlab" / "item_catalog.json"
DDRAGON = "https://ddragon.leagueoflegends.com"


def build_catalog(raw: dict, version: str) -> dict:
    data = raw["data"]
    on_rift = {i: it for i, it in data.items() if it.get("maps", {}).get("11")}
    items = {}
    for item_id, it in on_rift.items():
        gold = it["gold"]
        upgrades = [u for u in it.get("into", []) if on_rift.get(u, {}).get("gold", {}).get("purchasable")]
        items[item_id] = {
            "name": it["name"],
            "gold": gold["total"],
            "purchasable": gold["purchasable"],
            "from": it.get("from", []),
            "tags": [t for t in it.get("tags", []) if t in ("Boots", "Consumable", "Trinket")],
            "upgradable": bool(upgrades),
        }
    return {"version": version, "items": items}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", help="Data Dragon version (default: latest)")
    args = parser.parse_args(argv)
    version = args.version or httpx.get(f"{DDRAGON}/api/versions.json", timeout=30).json()[0]
    raw = httpx.get(f"{DDRAGON}/cdn/{version}/data/fr_FR/item.json", timeout=30).json()
    catalog = build_catalog(raw, version)
    OUT.write_text(json.dumps(catalog, ensure_ascii=False, separators=(",", ":"), sort_keys=True), encoding="utf-8")
    print(f"{len(catalog['items'])} objets ({version}) -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
