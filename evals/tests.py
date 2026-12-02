"""How many tests pass, and how much of the core code do they run?"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree

from evals.report import save

# The parts that decide what is true and what money does.
CORE = {
    "domain": "packages/domain/",
    "ledger": "packages/ledger/",
    "evidence": "packages/evidence/",
    "release rule": "packages/domain/release.py",
    "AP2 checks": "packages/protocols/ap2.py",
}


def covered(files: dict[str, dict[str, dict[str, int]]], prefix: str) -> float:
    rows = [item["summary"] for path, item in files.items() if path.startswith(prefix)]
    total = sum(row["num_statements"] + row["num_branches"] for row in rows)
    hit = sum(row["covered_lines"] + row["covered_branches"] for row in rows)
    return round(100 * hit / total, 1)


async def run() -> None:
    with tempfile.TemporaryDirectory() as folder:
        junit, coverage = Path(folder) / "junit.xml", Path(folder) / "coverage.json"
        command = ["pytest", "-q", "--cov", f"--cov-report=json:{coverage}", f"--junitxml={junit}"]
        subprocess.run([sys.executable, "-m", *command], check=False, capture_output=True)
        cases = list(ElementTree.parse(junit).iter("testcase"))
        files = json.loads(coverage.read_text())["files"]
    suites: dict[str, dict[str, int]] = {}
    for case in cases:
        suite = suites.setdefault(case.attrib["classname"].split(".")[1], {"passed": 0, "other": 0})
        suite["other" if len(case) else "passed"] += 1
    schema_cases = [case for case in cases if "official_schema" in case.attrib["name"]]
    save(
        "tests",
        "Local Postgres and the local Stripe simulator. Coverage counts lines and branches.",
        {
            "passed": sum(suite["passed"] for suite in suites.values()),
            "failed_or_skipped": sum(suite["other"] for suite in suites.values()),
            "suites": dict(sorted(suites.items())),
            "acp_operations_fuzzed": len(schema_cases),
            "acp_operations_passed": sum(not len(case) for case in schema_cases),
            "acp_inputs_per_operation_up_to": 40,
            "core_coverage_percent": {
                name: covered(files, prefix) for name, prefix in CORE.items()
            },
        },
    )
