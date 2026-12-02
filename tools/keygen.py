"""Print a fresh master seed. Put it in the host's secret settings, never in the repo."""

import secrets

from packages.ledger.canonical import b64url_encode

if __name__ == "__main__":
    print(f"COUNTERSIGN_MASTER_SEED={b64url_encode(secrets.token_bytes(32))}")
