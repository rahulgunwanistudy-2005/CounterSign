"""Measure everything and rewrite evals/RESULTS.md.

uv run python -m evals            every section
uv run python -m evals verdicts   one section: verdicts, claims, adversarial, end_to_end, tests

end_to_end and tests need the local test database (TEST_DATABASE_URL, default
postgresql://localhost/countersign_test). No model and no Razorpay account are used: model
calls fall back to the fixed rules, and payments go to the built-in Razorpay simulator.
"""

import json
import os
import platform
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from evals import adversarial, claims, dataset, holdout, verdicts

HERE = Path(__file__).parent
RESULTS = HERE / "results"
ROOT = HERE.parent


def _pytest(*args: str, env: dict[str, str] | None = None) -> dict[str, Any]:
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *args],
        capture_output=True,
        text=True,
        cwd=ROOT,
        env={**os.environ, **(env or {})},
        check=False,
    )
    tail = done.stdout.strip().splitlines()[-1] if done.stdout.strip() else done.stderr[-300:]
    passed = int(m.group(1)) if (m := re.search(r"(\d+) passed", tail)) else 0
    failed = int(m.group(1)) if (m := re.search(r"(\d+) failed", tail)) else 0
    return {"passed": passed, "failed": failed, "summary": tail}


def tests() -> dict[str, Any]:
    from evals import end_to_end  # noqa: F401 - checks the database helpers import

    suite = _pytest("tests")
    properties = _pytest("tests/property", env={"HYPOTHESIS_PROFILE": "eval"})
    count = len(
        re.findall(
            r"^def test_",
            "".join(p.read_text() for p in (ROOT / "tests/property").glob("*.py")),
            re.M,
        )
    )
    return {"suite": suite, "properties": {**properties, "properties": count, "max_examples": 1000}}


SECTIONS = {
    "verdicts": lambda: {
        "development": verdicts.run(dataset.pairs()),
        "holdout": verdicts.run(holdout.pairs()),
    },
    "claims": claims.run,
    "adversarial": lambda: {
        "hostile_model": adversarial.hostile_model(),
        "files": adversarial.file_attacks(),
    },
    "end_to_end": lambda: __import__("evals.end_to_end", fromlist=["run"]).run(),
    "tests": tests,
}


def commit() -> str:
    done = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT
    )
    # The results this run is writing do not count as uncommitted code.
    dirty = subprocess.run(
        ["git", "status", "--porcelain", "--", ".", ":!evals/results", ":!evals/RESULTS.md"],
        capture_output=True,
        text=True,
        cwd=ROOT,
    ).stdout
    return done.stdout.strip() + ("+uncommitted" if dirty.strip() else "")


def main(names: list[str]) -> None:
    RESULTS.mkdir(exist_ok=True)
    for name in names or list(SECTIONS):
        print(f"measuring {name}…", flush=True)
        data = SECTIONS[name]()
        meta = {
            "measured_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "commit": commit(),
            "python": platform.python_version(),
            "machine": f"{platform.system()} {platform.machine()}, {os.cpu_count()} cores",
            "command": f"uv run python -m evals {name}",
        }
        (RESULTS / f"{name}.json").write_text(
            json.dumps({"meta": meta, **data}, indent=1, ensure_ascii=False) + "\n"
        )
    from evals.report import write

    write()
    print("wrote evals/RESULTS.md")


if __name__ == "__main__":
    main(sys.argv[1:])
