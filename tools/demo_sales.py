"""Make a few sample sales through the public demo, so a quiet site still shows real records.

    python -m tools.demo_sales --api https://your-api.example

Uses only what a visitor can do. Every sale runs in test mode and is written to the ledger.
"""

import argparse
import hashlib
import json
from itertools import count
from typing import Any, Literal

import httpx

SALES: tuple[tuple[Literal["purchase", "dispute"], bool], ...] = (
    ("purchase", True),
    ("purchase", False),
    ("dispute", False),
)


def solve(challenge: str, bits: int) -> str:
    for number in count():
        digest = hashlib.sha256(f"{challenge}.{number}".encode()).digest()
        if int.from_bytes(digest[:4]) >> (32 - bits) == 0:
            return str(number)
    raise AssertionError("unreachable")


def run(api: httpx.Client, scenario: str) -> dict[str, Any]:
    """Run one demo and return its final event."""
    puzzle = api.get("/v1/demo/puzzle").raise_for_status().json()
    answer = solve(puzzle["challenge"], puzzle["bits"])
    body = {"scenario": scenario, "challenge": puzzle["challenge"], "answer": answer}
    event = ""
    with api.stream("POST", "/v1/demo/runs", json=body) as reply:
        reply.raise_for_status()
        for line in reply.iter_lines():
            if line.startswith("event: "):
                event = line.removeprefix("event: ")
            elif event == "done" and line.startswith("data: "):
                return dict(json.loads(line.removeprefix("data: ")))
    raise SystemExit(f"the {scenario} demo stopped early")


def main() -> None:
    parser = argparse.ArgumentParser(description="Make sample sales through the public demo")
    parser.add_argument("--api", default="http://localhost:8000")
    with httpx.Client(base_url=parser.parse_args().api, timeout=90) as api:
        for scenario, confirm in SALES:
            done = run(api, scenario)
            if confirm:
                token = done["inbox_url"].partition("#")[2]
                headers = {"Authorization": f"Bearer {token}"}
                api.post("/v1/buyer/email/confirm", headers=headers).raise_for_status()
            print(f"{scenario}: {done['order_id']}{' (confirmed by email)' if confirm else ''}")


if __name__ == "__main__":
    main()
