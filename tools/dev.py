"""Run the whole service on this machine: database setup, Stripe simulator, API and worker.

python -m tools.dev        everything, plus the website on port 3000
python -m tools.dev api    everything except the website
"""

import os
import signal
import subprocess
import sys
import time

DEFAULTS = {
    "DATABASE_URL": "postgresql://localhost/countersign_dev",
    "STRIPE_API_BASE": "http://127.0.0.1:12111",
    "COUNTERSIGN_DEMO_MODE": "true",
    "COUNTERSIGN_EMBEDDED_WORKER": "true",
    # The payout clock runs faster here: one policy day takes twenty seconds.
    "COUNTERSIGN_SECONDS_PER_POLICY_DAY": "20",
}


def main(target: str) -> int:
    env = {**DEFAULTS, **os.environ}
    for setup in (["alembic", "upgrade", "head"], ["infra.seed"]):
        subprocess.run([sys.executable, "-m", *setup], env=env, check=True)
    serve = ["uvicorn", "apps.api.main:app_from_environment", "--factory", "--port", "8000"]
    commands = [[sys.executable, "-m", *serve]]
    if env["STRIPE_API_BASE"] == DEFAULTS["STRIPE_API_BASE"]:
        commands.insert(0, [sys.executable, "-m", "tools.stripe_simulator"])
    if target == "all":
        commands.append(["pnpm", "--filter", "@countersign/web", "dev"])
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    running = [subprocess.Popen(command, env=env) for command in commands]
    try:
        while all(process.poll() is None for process in running):
            time.sleep(0.5)
    except KeyboardInterrupt:
        return 0
    finally:
        for process in running:
            process.terminate()
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "all"))
