"""Run the measurements and write evals/RESULTS.md.

python -m evals                 everything
python -m evals release packets only these
"""

import argparse
import asyncio
import importlib

from evals.summary import write

MEASUREMENTS = (
    "packets",
    "grounding",
    "injection",
    "release",
    "latency",
    "load",
    "tests",
    "lighthouse",
)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(prog="python -m evals")
    parser.add_argument("names", nargs="*", metavar="name", help=", ".join(MEASUREMENTS))
    names = parser.parse_args().names or MEASUREMENTS
    if unknown := set(names) - set(MEASUREMENTS):
        parser.error(f"unknown measurement: {', '.join(sorted(unknown))}")
    for name in names:
        print(f"{name} ...", flush=True)
        asyncio.run(importlib.import_module(f"evals.{name}").run())
    write()
