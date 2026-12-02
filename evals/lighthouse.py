"""Lighthouse scores for the pages a visitor sees first, on the running site."""

import json
import os
import subprocess
import urllib.request
from typing import Any

from evals.report import save

SITE = os.environ.get("SITE_URL", "http://localhost:3000")
API = os.environ.get("API_URL", "http://localhost:8000")
LIGHTHOUSE = "lighthouse@13.6.0"
CATEGORIES = ("performance", "accessibility", "best-practices")


def scores(url: str) -> dict[str, Any]:
    flags = ["--quiet", "--output=json", "--chrome-flags=--headless=new"]
    only = f"--only-categories={','.join(CATEGORIES)}"
    command = ["npx", "-y", LIGHTHOUSE, url, *flags, only]
    ran = subprocess.run(command, capture_output=True, check=True, text=True)
    categories = json.loads(ran.stdout)["categories"]
    return {name: round(categories[name]["score"] * 100) for name in CATEGORIES}


async def run() -> None:
    with urllib.request.urlopen(f"{API}/v1/console") as reply:
        order = json.load(reply)["orders"][0]["id"]
    pages = {"/": "/", "/demo": "/demo", "/r/[id]": f"/r/{order}"}
    save(
        "lighthouse",
        f"{LIGHTHOUSE}, mobile settings with slowed network and CPU, production build at {SITE}.",
        {name: scores(SITE + path) for name, path in pages.items()},
    )
